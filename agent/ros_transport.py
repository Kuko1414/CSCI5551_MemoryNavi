"""Run the ROS side of a tool inside the Spark ROS container."""
import asyncio
import json
import os


def ros_command(script):
    from .task_state import CURRENT_TASK

    command = ['docker', 'exec', '-i', '-e', 'RCUTILS_LOGGING_USE_STDOUT=0',
               os.getenv('ROBOT_DOCKER_CONTAINER', 'csci5551-course-slim'),
               os.getenv('ROBOT_DOCKER_ENTRYPOINT', '/usr/local/bin/room-memory-entrypoint'),
               '/usr/bin/python3', '/project/scripts/run_ros_tool.py']
    state = CURRENT_TASK.get()
    if state is not None:
        command.extend(['--task-id', state.remote_token])
    return [*command, '/project/' + script]


async def start_ros_process(script):
    from .task_state import CURRENT_TASK
    process = await asyncio.create_subprocess_exec(
        *ros_command(script), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    state = CURRENT_TASK.get()
    if state is not None:
        state.processes.add(process)
    return process


async def run_ros_json(script, payload=None):
    """One tool process, with streamed ROS execution phases and cancellation."""
    from .task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    process = await start_ros_process(script)
    errors = []
    async def read_errors():
        while line := await process.stderr.readline():
            if state is not None and line.startswith(b'MEMORYNAVI_PHASE '):
                event = json.loads(line[len(b'MEMORYNAVI_PHASE '):])
                if event['event'] == 'phase_start' and event['phase'] == 'motion':
                    state.motion_generation += 1
                if event['event'] == 'phase_end' and event.get('phase') == 'motion' and event.get('sim_time') is not None:
                    state.result.last_motion_end_sim_time = event['sim_time']
                state.event(event)
            else:
                errors.append(line.decode(errors='replace'))
    async def exchange():
        process.stdin.write(json.dumps(payload).encode())
        await process.stdin.drain()
        process.stdin.close()
        return await process.stdout.read()
    readers = [asyncio.create_task(exchange()), asyncio.create_task(read_errors())]
    try:
        stdout, _ = await asyncio.gather(*readers)
        await process.wait()
        if process.returncode:
            # Keep credentials out of exception/log text from external tools.
            if state is not None:
                state.save(f'tools/process-{process.pid}-stderr.json', errors)
            raise RuntimeError(f'{script}: ROS process exited with code {process.returncode}')
        return json.loads(stdout)
    finally:
        for reader in readers:
            if not reader.done():
                reader.cancel()
        await asyncio.gather(*readers, return_exceptions=True)
        if state is None and process.returncode is None:
            await terminate_process(process)
        if state is not None and process.returncode is not None:
            state.processes.discard(process)


async def terminate_process(process):
    if process.returncode is None:
        try:
            process.terminate()
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(process.wait(), 2.)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()


async def cancel_tool_processes(state):
    """Terminate remote ROS Python processes as well as local Docker clients."""
    if state.processes:
        process = None
        try:
            command = ros_command('scripts/cancel_task_tools.py')
            process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            stdout, _ = await asyncio.wait_for(process.communicate(json.dumps(state.remote_token).encode()), 5.)
            state.save('process_cleanup.json', json.loads(stdout) if process.returncode == 0 else
                       {'status': 'failed', 'returncode': process.returncode})
        except Exception as exc:
            state.save('process_cleanup.json', {'status': 'failed', 'error': type(exc).__name__})
        finally:
            if process is not None:
                await terminate_process(process)
    for process in list(state.processes):
        try:
            await terminate_process(process)
        except Exception as exc:
            state.save(f'process-{process.pid}-cleanup-error.json', {'type': type(exc).__name__})
    state.processes.clear()

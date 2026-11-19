"""Run the ROS half of an Agent tool in the selected local runtime."""
import os
import asyncio
import json
from pathlib import PurePosixPath
import subprocess
import sys

from .config import PROJECT_DIR, WSL_DISTRO


SUBPROCESS_OPTIONS = (
    {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
)


def ros_command(script, wsl_command):
    runtime = os.getenv('ROBOT_RUNTIME', 'docker')
    python_command = ['/usr/bin/python3', '/project/scripts/run_ros_tool.py',
                      str(PurePosixPath('/project') / script)]
    from .task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    if state is not None:
        python_command[2:2] = ['--task-id', state.remote_token]
    if runtime == 'local':
        entrypoint = os.getenv('ROBOT_ROS_ENTRYPOINT', '/usr/local/bin/sim-entrypoint.sh')
        return [entrypoint, *python_command]
    if runtime == 'docker':
        windows = sys.platform == 'win32'
        container = os.getenv('ROBOT_DOCKER_CONTAINER',
                              'csci5551-native-ros-1' if windows else 'csci5551-room-memory')
        entrypoint = os.getenv('ROBOT_DOCKER_ENTRYPOINT',
                               'sim-entrypoint.sh' if windows else '/usr/local/bin/room-memory-entrypoint')
        return ['docker', 'exec', '-i', '-e', 'RCUTILS_LOGGING_USE_STDOUT=0',
                container, entrypoint, *python_command]
    wsl_command = wsl_command.replace(
        'exec /usr/bin/python3 ' + script,
        'exec /usr/bin/python3 scripts/run_ros_tool.py ' + script,
    )
    if state is not None:
        wsl_command = wsl_command.replace('scripts/run_ros_tool.py ',
            'scripts/run_ros_tool.py --task-id ' + state.remote_token + ' ')
    return ['wsl.exe', '-d', WSL_DISTRO, '--cd', str(PROJECT_DIR),
            '--', 'bash', '-c', wsl_command]


async def start_ros_process(script, command):
    from .task_state import CURRENT_TASK
    process = await asyncio.create_subprocess_exec(
        *ros_command(script, command), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        **SUBPROCESS_OPTIONS)
    state = CURRENT_TASK.get()
    if state is not None:
        state.processes.add(process)
    return process


async def run_ros_json(script, command, payload=None):
    """One tool process, with streamed ROS execution phases and cancellation."""
    from .task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    process = await start_ros_process(script, command)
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
    """Terminate remote ROS Python processes as well as local docker/WSL clients."""
    if state.processes:
        process = None
        try:
            command = ros_command('scripts/cancel_task_tools.py',
                'exec /usr/bin/python3 scripts/cancel_task_tools.py')
            process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, **SUBPROCESS_OPTIONS)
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

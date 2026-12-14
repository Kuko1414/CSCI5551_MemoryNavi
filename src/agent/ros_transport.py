"""Run one ROS action in the simulation container and read its JSON response."""

import asyncio
import json
import os

CONTAINER = os.getenv("ROBOT_DOCKER_CONTAINER", "memorynavi-course")


async def run_ros_json(script, payload=None):
    from .task_state import CURRENT_TASK

    state = CURRENT_TASK.get()
    moves = script in ("navigate_to", "approach") or (script == "get_observation" and payload != "front")
    if state and moves:
        state.motion_generation += 1

    # Docker exec cannot forward a cancellation. Read the worker PID before running it.
    process = await asyncio.create_subprocess_exec(
        "docker",
        "exec",
        "-i",
        "-e",
        "RCUTILS_LOGGING_USE_STDOUT=0",
        CONTAINER,
        "/usr/local/bin/room-memory-entrypoint",
        "sh",
        "-c",
        'echo $$; exec python3 "$1"',
        "tool",
        f"/project/src/agent/tools/{script}.py",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    pid = (await process.stdout.readline()).strip()
    try:
        output, errors = await process.communicate(json.dumps(payload).encode())
    except asyncio.CancelledError:
        if pid.isdigit() and process.returncode is None:
            cancel = await asyncio.create_subprocess_exec("docker", "exec", CONTAINER, "kill", pid)
            await cancel.wait()
            await process.wait()
        raise
    if process.returncode:
        raise RuntimeError(f"ROS tool {script} failed. {errors.decode().strip()}")
    return json.loads(output)

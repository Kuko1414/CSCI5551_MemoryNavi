"""Continuous velocity tool and its ROS execution entry point."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import sys

if __name__ != '__main__':
    from ..ros_transport import start_ros_process, terminate_process


ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/publish_velocity.py
"""
_process = None


async def _send_command(command):
    _process.stdin.write((json.dumps(command) + '\n').encode())
    await _process.stdin.drain()
    return json.loads(await _process.stdout.readline())


async def _send_velocity(linear, angular):
    return await _send_command({'linear': linear, 'angular': angular})


async def publish_velocity(linear: float, angular: float) -> dict:
    """Keep publishing body-frame velocity until the next command or stop.

    Args:
        linear: Forward speed in metres per second; negative moves backward.
        angular: Yaw speed in radians per second; positive turns left, negative
            turns right. Set linear to 0 to rotate in place. Set both values to
            0 to stop. Observation also stops motion before turning the camera.

    Returns:
        The requested velocities and whether publication is active or stopped.
        Motion continues after this tool returns, including between chat turns.
    """
    global _process
    if _process is None:
        _process = await start_ros_process('agent/tools/publish_velocity.py', ROS_COMMAND)
    from ..task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    if state is not None and (linear or angular):
        state.motion_generation += 1
    return await _send_velocity(linear, angular)


async def stop_velocity():
    if _process is not None:
        await _send_velocity(0, 0)


async def pause_velocity():
    if _process is not None:
        await _send_command({'pause': True})


async def close_velocity():
    global _process
    if _process is not None:
        try:
            _process.stdin.close()
            await asyncio.wait_for(_process.wait(), 2.)
        finally:
            await terminate_process(_process)
            _process = None


@asynccontextmanager
async def velocity_lifespan(app=None):
    try:
        yield
    finally:
        await close_velocity()


def run_ros():
    import rclpy
    from geometry_msgs.msg import Twist
    from rclpy.clock import Clock, ClockType
    from room_memory.ros_client import RosClient

    rclpy.init()
    client = RosClient('agno_velocity')
    publisher = client.create_publisher(Twist, '/cmd_vel_nav', 10)
    command = Twist()
    # Wall time keeps commands fresh when Webots runs slower than real time.
    timer = client.create_timer(
        .1, lambda: publisher.publish(command),
        clock=Clock(clock_type=ClockType.STEADY_TIME),
    )
    timer.cancel()
    for line in sys.stdin:
        values = json.loads(line)
        timer.cancel()
        if 'pause' in values:
            print(json.dumps({'status': 'paused'}), flush=True)
            continue
        command = Twist()
        command.linear.x = float(values['linear'])
        command.angular.z = float(values['angular'])
        moving = command.linear.x != 0 or command.angular.z != 0
        if moving:
            client.set_motion(True)
            publisher.publish(command)
            timer.reset()
        else:
            publisher.publish(command)
            client.stop()
        print(json.dumps({
            'linear': command.linear.x,
            'angular': command.angular.z,
            'status': 'publishing' if moving else 'stopped',
        }), flush=True)
    timer.cancel()
    publisher.publish(Twist())
    client.stop()
    client.close()
    rclpy.shutdown()


if __name__ == '__main__':
    run_ros()

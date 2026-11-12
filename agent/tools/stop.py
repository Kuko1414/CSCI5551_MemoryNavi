"""Stop through the simulator's motor-enable service and report its state."""
from __future__ import annotations

import asyncio
import json
import sys

if __name__ != '__main__':
    from ..ros_transport import SUBPROCESS_OPTIONS, ros_command
    from .publish_velocity import pause_velocity


ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/stop.py
"""


async def stop(enabled: bool = False, finish: bool = False, report: str = '') -> dict:
    """Set the bottom-level motor-enable flag and report pose and velocity.

    Args:
        enabled: Pass false to stop directly at the motors. This is the
            /set_motion_enabled flag; true releases the motion disable.
        finish: True only when ending the entire task, including an honest
            incomplete/blocked result. False for initial or intermediate stops.
        report: Final report when finish=True, including actual visual frame,
            measured target distance, completion and any unmet requirements.

    Returns:
        Motion-enable state, stationary pose, measured velocity and observation
        ID. Continuous velocity publication is paused without publishing a new
        velocity command. Stopping also cancels active Nav2 navigation and backup.
        finish=True ends the Agno run after the actual stop result is returned.
    """
    await pause_velocity()
    process = await asyncio.create_subprocess_exec(
        *ros_command('agent/tools/stop.py', ROS_COMMAND),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        **SUBPROCESS_OPTIONS,
    )
    stdout, _ = await process.communicate(json.dumps(enabled).encode())
    result = json.loads(stdout)
    if finish:
        result.update(task_finished=True, report=report)
    return result


def finish_stop(fc):
    """Use Agno's native per-call stop flag after the motor command completes."""
    finished = fc.arguments.get('finish', False) and not fc.arguments.get('enabled', False)
    fc.function.stop_after_tool_call = finished
    fc.function.show_result = finished


def stop_function(entrypoint=stop):
    from agno.tools.function import Function
    function = Function.from_callable(entrypoint)
    function.post_hook = finish_stop
    return function


def stop_ros(enabled):
    import rclpy
    from action_msgs.srv import CancelGoal
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient('agno_stop')
    client.set_motion(enabled)
    if not enabled:
        for action in ('/navigate_to_pose', '/backup', '/drive_on_heading', '/spin'):
            cancel = client.create_client(CancelGoal, action + '/_action/cancel_goal')
            client.service(cancel, CancelGoal.Request())
    obs = client.await_stationary(client.get_clock().now().nanoseconds)
    result = {
        'status': 'enabled' if enabled else 'stopped',
        'motion_enabled': enabled,
        'pose': pose_xyyaw(obs.pose),
        'velocity': {'linear': obs.velocity.linear.x, 'angular': obs.velocity.angular.z},
        'observation_id': obs.observation_id,
    }
    client.close()
    rclpy.shutdown()
    return result


if __name__ == '__main__':
    print(json.dumps(stop_ros(json.load(sys.stdin))))

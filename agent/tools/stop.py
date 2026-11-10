"""Stop through the simulator's motor-enable service and report its state."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys

if __name__ != '__main__':
    from ..ros_transport import ros_command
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


async def stop(enabled: bool = False) -> dict:
    """Set the bottom-level motor-enable flag and report pose and velocity.

    Args:
        enabled: Pass false to stop directly at the motors. This is the
            /set_motion_enabled flag; true releases the motion disable.

    Returns:
        Motion-enable state, stationary pose, measured velocity and observation
        ID. Continuous velocity publication is paused without publishing a new
        velocity command. Stopping also cancels active Nav2 navigation and backup.
        A progress report does not end the agent's task.
    """
    await pause_velocity()
    process = await asyncio.create_subprocess_exec(
        *ros_command('agent/tools/stop.py', ROS_COMMAND),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    stdout, _ = await process.communicate(json.dumps(enabled).encode())
    return json.loads(stdout)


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

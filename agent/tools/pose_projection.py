"""Measure planar distance to a map point using the robot's ROS pose."""
from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys

if __name__ != '__main__':
    from ..ros_transport import ros_command


ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/pose_projection.py
"""


async def pose_projection(x: float, y: float) -> dict:
    """Measure straight-line distance from the robot to a map point.

    Args:
        x: Target x coordinate in the map frame, in metres.
        y: Target y coordinate in the map frame, in metres.

    Returns:
        distance_m, robot_pose [x, y, yaw], target [x, y], frame_id and
        observation_id from the current ROS observation. Map and odom coincide
        in this project. This is planar
        Euclidean distance, not path length or an image-pixel projection.
        The tool does not move, turn or stop the robot.
    """
    process = await asyncio.create_subprocess_exec(
        *ros_command('agent/tools/pose_projection.py', ROS_COMMAND),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    stdout, _ = await process.communicate(json.dumps({'x': x, 'y': y}).encode())
    return json.loads(stdout)


def project_ros(x, y):
    import rclpy
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient('agno_pose_projection')
    obs = client.observe()
    pose = pose_xyyaw(obs.pose)
    result = {
        'distance_m': math.hypot(x - pose[0], y - pose[1]),
        'robot_pose': pose,
        'target': [x, y],
        'frame_id': 'map',
        'observation_id': obs.observation_id,
    }
    client.close()
    rclpy.shutdown()
    return result


if __name__ == '__main__':
    print(json.dumps(project_ros(**json.load(sys.stdin))))

"""Report surrounding free space from one ROS laser scan."""
from __future__ import annotations

import asyncio
import json
import math
import subprocess

if __name__ != '__main__':
    from ..ros_transport import ros_command
    from .motion_geometry import DIRECTION_ANGLES
    from .body_geometry import read_body_geometry
else:
    from motion_geometry import DIRECTION_ANGLES
    from body_geometry import read_body_geometry


SECTOR_WIDTH_DEG = 45
OPEN_DISTANCE_M = 1.0
ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/check_occupation.py
"""


async def check_occupation() -> dict:
    """Read the current 360-degree lidar scan and report surrounding free space.

    Returns:
        Eight 45-degree sectors with clear_distance_m measured from the lidar
        centre, capped at range_max_m when no obstacle is detected. Angles are
        relative to the robot: front 0 degrees, left +90, right -90, back 180.
        open_directions lists sectors whose nearest reading is at least 1 metre.
        navigation_options reports available_body_travel_m after a full-body
        rotation and straight sweep, plus rotation_clear and computed targets.
        These use ALL scan points and Nav2's wheel envelope/padding; raw sector
        distances are still measured from the sensor. stopping_speed_m_s is an
        ideal braking estimate from configured deceleration and response time,
        not a commanded speed. No fixed minimum clearance is imposed.
        feasible remains null: Nav2 determines route reachability and may find
        a curved route even when a direct rotation/straight sweep is blocked.
        A single horizontal scan cannot guarantee physical collision freedom.
        The tool does not move, turn or stop the robot.
    """
    process = await asyncio.create_subprocess_exec(
        *ros_command('agent/tools/check_occupation.py', ROS_COMMAND),
        stdout=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    stdout, _ = await process.communicate()
    return json.loads(stdout)


def summarize_scan(scan):
    angles = [math.degrees(scan.angle_min + i * scan.angle_increment) for i in range(len(scan.ranges))]
    sectors = {}
    for direction, centre in DIRECTION_ANGLES.items():
        distance = min(scan.range_max, min(
            distance for angle, distance in zip(angles, scan.ranges)
            if -SECTOR_WIDTH_DEG / 2 <= (angle - centre + 180) % 360 - 180 < SECTOR_WIDTH_DEG / 2
        ))
        sectors[direction] = {'centre_deg': centre, 'clear_distance_m': distance}
    return {
        'frame_id': scan.header.frame_id,
        'stamp_ns': scan.header.stamp.sec * 1_000_000_000 + scan.header.stamp.nanosec,
        'range_max_m': scan.range_max,
        'sector_width_deg': SECTOR_WIDTH_DEG,
        'open_distance_m': OPEN_DISTANCE_M,
        'sectors': sectors,
        'open_directions': [
            direction for direction, sector in sectors.items()
            if sector['clear_distance_m'] >= OPEN_DISTANCE_M
        ],
    }


def occupation_ros():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.task import Future
    from sensor_msgs.msg import LaserScan

    rclpy.init()
    from room_memory.ros_client import RosClient, pose_xyyaw

    node = RosClient('agno_occupation')
    future = Future()
    subscription = node.create_subscription(LaserScan, '/scan', future.set_result, qos_profile_sensor_data)
    node.wait(future, 8.)
    node.destroy_subscription(subscription)
    scan = future.result()
    result = summarize_scan(scan)
    observation = node.observe()
    pose = pose_xyyaw(observation.pose)
    body = read_body_geometry(node)
    result.update(robot_pose=pose, observation_id=observation.observation_id,
                  navigation_options=body.options(scan, pose),
                  body_geometry=dict(half_length_m=body.half_x, half_width_m=body.half_y,
                      deceleration_m_s2=body.deceleration, response_time_s=body.response_time,
                      source='nav2_footprint_and_current_lidar',
                      distance_model='rotate_then_straight_swept_rectangle',
                      route_checked=False),
                  tool_collision_checks=False)
    node.close()
    rclpy.shutdown()
    return result


if __name__ == '__main__':
    print(json.dumps(occupation_ros()))

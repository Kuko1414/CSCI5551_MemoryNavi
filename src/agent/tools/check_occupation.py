"""Report surrounding free space from one ROS laser scan."""

from __future__ import annotations

import json
import math

if __name__ != "__main__":
    from ..ros_transport import run_ros_json
    from .motion_geometry import DIRECTION_ANGLES
    from .body_geometry import read_body_geometry
else:
    from motion_geometry import DIRECTION_ANGLES
    from body_geometry import read_body_geometry


SECTOR_WIDTH_DEG = 45
OPEN_DISTANCE_M = 1.0


async def check_occupation() -> dict:
    """Read the current lidar scan. Return eight sectors with available travel
    distance, turning clearance and stopping speed for the robot footprint.
    """
    return await run_ros_json("check_occupation")


def summarize_scan(scan):
    angles = [math.degrees(scan.angle_min + i * scan.angle_increment) for i in range(len(scan.ranges))]
    sectors = {}
    for direction, centre in DIRECTION_ANGLES.items():
        distance = min(
            scan.range_max,
            min(
                distance
                for angle, distance in zip(angles, scan.ranges)
                if -SECTOR_WIDTH_DEG / 2 <= (angle - centre + 180) % 360 - 180 < SECTOR_WIDTH_DEG / 2
            ),
        )
        sectors[direction] = {"centre_deg": centre, "clear_distance_m": distance}
    return {
        "frame_id": scan.header.frame_id,
        "stamp_ns": scan.header.stamp.sec * 1_000_000_000 + scan.header.stamp.nanosec,
        "range_max_m": scan.range_max,
        "sector_width_deg": SECTOR_WIDTH_DEG,
        "open_distance_m": OPEN_DISTANCE_M,
        "sectors": sectors,
        "open_directions": [
            direction
            for direction, sector in sectors.items()
            if sector["clear_distance_m"] >= OPEN_DISTANCE_M
        ],
    }


def occupation_ros():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.task import Future
    from sensor_msgs.msg import LaserScan

    rclpy.init()
    from room_memory.ros_client import RosClient, pose_xyyaw

    node = RosClient("agno_occupation")
    future = Future()
    subscription = node.create_subscription(LaserScan, "/scan", future.set_result, qos_profile_sensor_data)
    node.wait(future, 8.0)
    node.destroy_subscription(subscription)
    scan = future.result()
    result = summarize_scan(scan)
    observation = node.observe()
    pose = pose_xyyaw(observation.pose)
    body = read_body_geometry(node)
    result.update(
        robot_pose=pose,
        observation_id=observation.observation_id,
        navigation_options=body.options(scan, pose),
        body_geometry=dict(
            half_length_m=body.half_x,
            half_width_m=body.half_y,
            deceleration_m_s2=body.deceleration,
            response_time_s=body.response_time,
            source="nav2_footprint_and_current_lidar",
            distance_model="rotate_then_straight_swept_rectangle",
            route_checked=False,
        ),
        tool_collision_checks=False,
    )
    node.close()
    rclpy.shutdown()
    return result


if __name__ == "__main__":
    print(json.dumps(occupation_ros()))

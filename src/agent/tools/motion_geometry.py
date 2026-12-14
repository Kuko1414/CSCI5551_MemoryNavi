"""Calculate local motion from actual poses and Nav2 footprint/costmap data."""

import json
import math


DIRECTION_ANGLES = dict(
    front=0, front_left=45, left=90, back_left=135, back=180, back_right=-135, right=-90, front_right=-45
)
XY_TOLERANCE_M = 0.03
YAW_TOLERANCE_RAD = 0.05
MAX_STEP_M = 0.6
MIN_STEP_M = 0.15


def local_target(pose, direction, distance):
    """Compute a relative target only; Nav2 decides whether it is reachable."""
    distance_m = min(distance, MAX_STEP_M)
    bearing = pose[2] + math.radians(DIRECTION_ANGLES[direction])
    return dict(
        direction=direction,
        reverse=direction == "back",
        requested_distance_m=distance,
        planned_distance_m=distance_m,
        target=[pose[0] + distance_m * math.cos(bearing), pose[1] + distance_m * math.sin(bearing)],
        feasible=None,
        collision_checked=False,
        reason="delegated_to_nav2",
        limited_by_step=distance_m < distance,
    )


def standpoint_free(geometry, pose):
    # Reject off-map footprints before looking up cell costs.
    return geometry.clearance_at(pose) > geometry.step and 0 <= geometry.collision_cost(pose) < 254


def read_motion_geometry(client):
    """Read native global/local costmaps and the configured robot footprint."""
    from geometry_msgs.msg import Point32, Polygon
    from nav2_msgs.msg import Costmap
    from nav2_simple_commander.costmap_2d import PyCostmap2D
    from nav2_simple_commander.footprint_collision_checker import FootprintCollisionChecker
    from rcl_interfaces.srv import GetParameters
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from rclpy.task import Future
    from types import SimpleNamespace
    import numpy as np

    maps = {}
    ready = Future()

    def receive(name, message):
        maps[name] = message
        if len(maps) == 2 and not ready.done():
            ready.set_result(True)

    qos = QoSProfile(
        depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL
    )
    subscriptions = [
        client.create_subscription(
            Costmap, f"/{name}_costmap/costmap_raw", lambda msg, name=name: receive(name, msg), qos
        )
        for name in ["global", "local"]
    ]
    try:
        client.wait(ready, 8.0)
    finally:
        for subscription in subscriptions:
            client.destroy_subscription(subscription)
    remote = client.create_client(GetParameters, "/local_costmap/local_costmap/get_parameters")
    try:
        params = client.service(
            remote, GetParameters.Request(names=["footprint", "footprint_padding"])
        ).values
    finally:
        client.destroy_client(remote)
    vertices = json.loads(params[0].string_value)
    half_x = max(abs(p[0]) for p in vertices) + params[1].double_value
    half_y = max(abs(p[1]) for p in vertices) + params[1].double_value
    footprint = Polygon(
        points=[
            Point32(x=x, y=y)
            for x, y in [(-half_x, -half_y), (half_x, -half_y), (half_x, half_y), (-half_x, half_y)]
        ]
    )

    checkers = {}
    occupied = {}
    for name, message in maps.items():
        meta = message.metadata
        info = SimpleNamespace(
            width=meta.size_x, height=meta.size_y, resolution=meta.resolution, origin=meta.origin
        )
        grid = SimpleNamespace(info=info, header=message.header, data=message.data)
        checker = FootprintCollisionChecker()
        checker.setCostmap(PyCostmap2D(grid))
        checkers[name] = checker
        cells = np.asarray(message.data, dtype=np.uint8).reshape(meta.size_y, meta.size_x)
        yy, xx = np.nonzero(cells >= 254)
        occupied[name] = (
            meta.origin.position.x + (xx + 0.5) * meta.resolution,
            meta.origin.position.y + (yy + 0.5) * meta.resolution,
        )

    def active_maps(p):
        meta = maps["local"].metadata
        radius = math.hypot(half_x, half_y)
        if (
            meta.origin.position.x + radius
            <= p[0]
            < meta.origin.position.x + meta.size_x * meta.resolution - radius
            and meta.origin.position.y + radius
            <= p[1]
            < meta.origin.position.y + meta.size_y * meta.resolution - radius
        ):
            return ("global", "local")
        return ("global",)

    def clearance(p):
        distances = []
        cosine, sine = math.cos(p[2]), math.sin(p[2])
        for name in active_maps(p):
            xx, yy = occupied[name]
            dx, dy = xx - p[0], yy - p[1]
            bx, by = np.abs(cosine * dx + sine * dy), np.abs(-sine * dx + cosine * dy)
            if len(xx):
                distances.append(
                    float(np.hypot(np.maximum(bx - half_x, 0.0), np.maximum(by - half_y, 0.0)).min())
                )
            if name == "global":
                meta = maps[name].metadata
                ex, ey = (
                    abs(cosine) * half_x + abs(sine) * half_y,
                    abs(sine) * half_x + abs(cosine) * half_y,
                )
                distances.extend(
                    [
                        p[0] - ex - meta.origin.position.x,
                        p[1] - ey - meta.origin.position.y,
                        meta.origin.position.x + meta.size_x * meta.resolution - p[0] - ex,
                        meta.origin.position.y + meta.size_y * meta.resolution - p[1] - ey,
                    ]
                )
        return max(0.0, min(distances))

    def collision_cost(p):
        values = [checkers[name].footprintCostAtPose(*p, footprint) for name in active_maps(p)]
        return 255 if any(v < 0 for v in values) else max(values)

    step = min(msg.metadata.resolution for msg in maps.values()) / 2
    return SimpleNamespace(collision_cost=collision_cost, clearance_at=clearance, step=step)


def compute_path(client, start, target):
    from geometry_msgs.msg import PoseStamped
    from nav2_msgs.action import ComputePathToPose
    from rclpy.action import ActionClient

    action = ActionClient(client, ComputePathToPose, "/compute_path_to_pose")
    try:
        action.wait_for_server(timeout_sec=5.0)
        goal = ComputePathToPose.Goal()
        goal.goal = PoseStamped()
        goal.goal.header.frame_id = "map"
        goal.goal.header.stamp = client.get_clock().now().to_msg()
        goal.goal.pose.position.x, goal.goal.pose.position.y = map(float, target)
        yaw = math.atan2(target[1] - start[1], target[0] - start[0])
        goal.goal.pose.orientation.z, goal.goal.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        goal.use_start = True
        goal.start = PoseStamped()
        goal.start.header = goal.goal.header
        goal.start.pose.position.x, goal.start.pose.position.y = map(float, start[:2])
        goal.start.pose.orientation.z = math.sin(start[2] / 2)
        goal.start.pose.orientation.w = math.cos(start[2] / 2)
        goal.planner_id = "GridBased"
        handle = client.wait(action.send_goal_async(goal), 5.0)
        result = client.wait(handle.get_result_async(), 10.0)
        if result.status != 4:
            return []
        return [[p.pose.position.x, p.pose.position.y] for p in result.result.path.poses]
    finally:
        action.destroy()

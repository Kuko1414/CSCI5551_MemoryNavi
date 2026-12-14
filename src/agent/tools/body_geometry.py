"""Measured body sweeps; no clearance thresholds or motion supervision."""

import json
import math

if __package__:
    from .motion_geometry import DIRECTION_ANGLES
else:
    from motion_geometry import DIRECTION_ANGLES


def scan_points(scan):
    return [
        (
            r * math.cos(scan.angle_min + i * scan.angle_increment),
            r * math.sin(scan.angle_min + i * scan.angle_increment),
        )
        for i, r in enumerate(scan.ranges)
        if math.isfinite(r) and scan.range_min <= r < scan.range_max
    ]


class BodyGeometry:
    def __init__(self, footprint, padding=0.0, deceleration=0.5, response_time=0.0):
        self.half_x = max(abs(p[0]) for p in footprint) + padding
        self.half_y = max(abs(p[1]) for p in footprint) + padding
        self.radius = math.hypot(self.half_x, self.half_y)
        self.deceleration = deceleration
        self.response_time = response_time

    def rotation_clear(self, points, turn):
        """Test the complete rectangle rotation, including intermediate angles."""
        low, high = sorted((0.0, turn))
        for x, y in points:
            radius = math.hypot(x, y)
            if radius > self.radius:
                continue
            phase = math.atan2(y, x)
            angles = [low, high]
            # Membership in the rotating rectangle changes only at these roots.
            for side, offset in [(self.half_x, 0.0), (self.half_y, math.pi / 2)]:
                if radius >= side:
                    root = math.acos(side / radius)
                    for alpha in [
                        offset + root,
                        offset - root,
                        offset + math.pi + root,
                        offset + math.pi - root,
                    ]:
                        for winding in [-1, 0, 1]:
                            theta = phase - alpha + 2 * math.pi * winding
                            if low <= theta <= high:
                                angles.append(theta)
            angles.sort()
            samples = angles + [(a + b) / 2 for a, b in zip(angles, angles[1:])]
            if any(
                abs(x * math.cos(a) + y * math.sin(a)) <= self.half_x + 1e-12
                and abs(-x * math.sin(a) + y * math.cos(a)) <= self.half_y + 1e-12
                for a in samples
            ):
                return False
        return True

    def travel(self, points, heading, reverse, horizon):
        """First contact along a straight swept rectangle, measured from the body."""
        distance = max(0.0, horizon - self.radius)
        c, s = math.cos(heading), math.sin(heading)
        sign = -1 if reverse else 1
        for px, py in points:
            x, y = sign * (c * px + s * py), -s * px + c * py
            if abs(y) <= self.half_y and x >= -self.half_x:
                distance = min(distance, max(0.0, x - self.half_x))
        return distance

    def stopping_speed(self, distance):
        # d = v*t + v^2/(2*a), using the configured smoother deceleration.
        a, t = self.deceleration, self.response_time
        return a * (math.sqrt(t * t + 2 * distance / a) - t)

    def options(self, scan, pose, requested_distance=0.6):
        points = scan_points(scan)
        result = {}
        for name, angle in DIRECTION_ANGLES.items():
            reverse = name == "back"
            turn = 0.0 if reverse else math.radians(angle)
            can_turn = self.rotation_clear(points, turn)
            travel = self.travel(points, turn, reverse, scan.range_max)
            available = travel if can_turn else 0.0
            distance = min(requested_distance, available)
            bearing = pose[2] + math.radians(angle)
            result[name] = dict(
                direction=name,
                reverse=reverse,
                rotation_clear=can_turn,
                straight_body_travel_m=travel,
                available_body_travel_m=available,
                planned_distance_m=distance,
                requested_distance_m=requested_distance,
                target=[pose[0] + distance * math.cos(bearing), pose[1] + distance * math.sin(bearing)],
                stopping_speed_m_s=self.stopping_speed(available),
                feasible=None,
                collision_checked=False,
                reason="lidar_body_sweep_nav2_plans_route",
            )
        return result


def read_body_geometry(client):
    """Use the same rectangular wheel envelope and padding as Nav2."""
    from rcl_interfaces.srv import GetParameters

    def values(node, names):
        remote = client.create_client(GetParameters, node + "/get_parameters")
        result = client.service(remote, GetParameters.Request(names=names)).values
        client.destroy_client(remote)
        return result

    footprint, padding, frequency = values(
        "/local_costmap/local_costmap", ["footprint", "footprint_padding", "update_frequency"]
    )
    deceleration = values("/velocity_smoother", ["max_decel"])[0].double_array_value[0]
    control_frequency = values("/controller_server", ["controller_frequency"])[0].double_value
    return BodyGeometry(
        json.loads(footprint.string_value),
        padding.double_value,
        abs(deceleration),
        1 / frequency.double_value + 1 / control_frequency,
    )


def read_body_scan(client):
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.task import Future
    from sensor_msgs.msg import LaserScan

    ready = Future()
    subscription = client.create_subscription(
        LaserScan,
        "/scan",
        lambda msg: ready.set_result(msg) if not ready.done() else None,
        qos_profile_sensor_data,
    )
    try:
        client.wait(ready, 8.0)
        return read_body_geometry(client), ready.result()
    finally:
        client.destroy_subscription(subscription)

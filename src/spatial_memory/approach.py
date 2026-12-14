"""Choose a reachable camera pose for a remembered box or a projected point."""
import itertools
import math
import time

import numpy as np

from .frames import BASE_CAMERA_QUAT, BASE_CAMERA_XYZ, pose_matrix
from .geometry import polygon_distance


def angle_difference(a, b):
    return math.atan2(math.sin(a - b), math.cos(a - b))


def boundary_distance(xy, bounds):
    low, high = np.asarray(bounds, float)
    return float(np.linalg.norm(np.clip(xy, low[:2], high[:2]) - xy))


def turn_radius(geometry):
    extent = np.max(np.abs(geometry["footprint"]), axis=0) + geometry["footprint_padding"]
    return math.hypot(*extent)


def clearance(xy, boxes):
    delta = np.maximum(np.maximum(boxes[:, :2] - xy, xy - boxes[:, 2:]), 0)
    return np.linalg.norm(delta, axis=1).min(initial=math.inf)


def landing_path_clear(path, goal, geometry):
    """Reserve space to turn throughout the last 60 cm of the approach."""
    radius = turn_radius(geometry) + geometry["resolution"] / math.sqrt(2)
    boxes = np.asarray(geometry["obstacles"], float).reshape(-1, 4)
    center = np.asarray(goal[:2])
    nearby = np.all((boxes[:, :2] <= center + .60 + radius)
                    & (boxes[:, 2:] >= center - .60 - radius), axis=1)
    boxes = boxes[nearby]
    for xy in np.asarray([*path, goal])[:, :2]:
        if math.dist(xy, center) <= .60 and clearance(xy, boxes) <= radius:
            return False
    return True


def visible_samples(goal, samples, camera):
    """Count target points that project into the image at a proposed pose."""
    x, y, yaw = goal
    base = pose_matrix([x, y, camera["base_z"]], [0, 0, math.sin(yaw / 2), math.cos(yaw / 2)])
    transform = base @ pose_matrix(BASE_CAMERA_XYZ, BASE_CAMERA_QUAT)
    points = np.linalg.inv(transform) @ samples
    x, y, z = points[:3, points[2] > .03]
    k = camera["k"]
    u, v = k[0] * x / z + k[2], k[4] * y / z + k[5]
    return np.count_nonzero((u >= 0) & (u < camera["width"]) & (v >= 0) & (v < camera["height"]))


def candidates(bounds, start, camera, standoff):
    low, high = np.asarray(bounds, float)
    center, half = (low + high) / 2, (high - low) / 2
    corners = itertools.product([low[0], high[0]], [low[1], high[1]])
    aims = [center[:2], *corners]
    grid = itertools.product([low[0], center[0], high[0]], [low[1], center[1], high[1]],
                             np.linspace(low[2], high[2], 5), [1.])
    samples = np.array(list(grid)).T
    seen = set()
    for distance in (standoff, standoff + .10):
        for angle in np.linspace(0, 2 * math.pi, 24, endpoint=False):
            direction = np.array([math.cos(angle), math.sin(angle)])
            side = np.where(abs(direction) < 1e-8, 0., np.sign(direction))
            xy = center[:2] + half[:2] * side + distance * direction
            headings = [math.atan2(y - xy[1], x - xy[0]) for x, y in aims]
            for yaw in [*headings, start[2]]:
                goal = [float(xy[0]), float(xy[1]), yaw]
                key = tuple(round(v, 5) for v in goal)
                if key in seen:
                    continue
                seen.add(key)
                count = visible_samples(goal, samples, camera)
                if count:
                    travel = math.dist(start[:2], xy) + .05 * abs(angle_difference(yaw, start[2]))
                    yield -count, travel, goal


def plan_approach(target, start, geometry, camera, planner, pose_check):
    deadline = time.monotonic() + 30
    bounds = target.get("aabb")
    if bounds is None:
        if target.get("surface_point") is None:
            return dict(status="no_geometry", reason="target_has_no_metric_geometry")
        bounds = [target["surface_point"]] * 2
    limit = target.get("within_distance_m", math.inf)
    # Leave space for the camera to frame the whole object on photo tasks.
    standoff = 1.10 if math.isinf(limit) else min(.60, max(.1, limit))
    options = sorted(candidates(bounds, start, camera, standoff))
    if not options:
        return dict(status="no_view_candidate", reason="no_sampled_pose_satisfies_frustum")
    options = [row for row in options if boundary_distance(row[2][:2], bounds) <= limit]
    if not options:
        return dict(status="no_view_candidate", reason="no_sampled_pose_within_requested_distance")

    # Try positions in the target room first, then alternate headings at the same XY.
    center = np.mean(bounds, axis=0)
    regions = [r["polygon"] for r in geometry["rooms"] if polygon_distance(center, r["polygon"]) == 0]
    feasible = []
    for score, travel, goal in options:
        if time.monotonic() >= deadline:
            break
        if pose_check(goal):
            outside = all(polygon_distance(goal, region) > 0 for region in regions)
            feasible.append((outside, score, travel, goal))
    if not feasible:
        return dict(status="no_free_pose", reason="candidate_footprints_blocked")

    unique, extra, seen = [], [], set()
    for _, score, _, goal in sorted(feasible):
        key = tuple(round(v, 4) for v in goal[:2])
        (extra if key in seen else unique).append((score, goal))
        seen.add(key)

    boxes = np.asarray(geometry["obstacles"], float).reshape(-1, 4)
    attempts, routes = [], []
    for score, goal in (unique + extra)[:8]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        response = planner(start, goal, remaining)
        attempts.append(dict(reason=response.get("reason")))
        if response["status"] == "succeeded" and response.get("path"):
            path = response["path"]
            length = sum(math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:]))
            margin = clearance(goal[:2], boxes) - turn_radius(geometry)
            routes.append((margin < geometry["resolution"], score, length, goal))
    if not routes:
        return dict(status="no_path", reason="sampled_candidates_exhausted_or_timeout", attempts=attempts)
    return dict(status="ready", goal_pose=min(routes)[-1])

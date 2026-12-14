"""Locate the robot and its target in the apartment's floor polygons."""
import math


def polygon_distance(point, polygon):
    """Return zero inside the room and distance to the nearest edge outside it."""
    x, y = point[:2]
    inside = False
    nearest = math.inf
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        dx, dy = bx - ax, by - ay
        t = ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)
        t = max(0, min(1, t))
        nearest = min(nearest, math.hypot(x - ax - t * dx, y - ay - t * dy))
        if (ay > y) != (by > y) and x < ax + (y - ay) * dx / dy:
            inside = not inside
    return 0.0 if inside or nearest < 1e-7 else nearest


def room_at_pose(pose, rooms):
    if pose is None:
        return None
    distance, room = min((polygon_distance(pose, r["polygon"]), r["id"]) for r in rooms)
    return room if distance <= 0.35 else None

"""Task-independent geometric catalog helpers."""
import math


def room_at_pose(point, rooms):
    """Host-side point membership without an OpenCV runtime dependency."""
    x, y = point[:2]
    distances = []
    for room in rooms:
        polygon = room['polygon']
        inside_polygon, nearest = False, float('inf')
        for a, b in zip(polygon, polygon[1:] + polygon[:1]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            t = max(0., min(1., ((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy))) if dx or dy else 0.
            nearest = min(nearest, math.hypot(x-a[0]-t*dx, y-a[1]-t*dy))
            if (a[1] > y) != (b[1] > y) and x < a[0]+(y-a[1])*dx/dy:
                inside_polygon = not inside_polygon
        distances.append((0. if inside_polygon or nearest < 1e-7 else nearest, room['id']))
    best = min(distances, default=(float('inf'), None))
    return best[1] if best[0] <= .35 else None

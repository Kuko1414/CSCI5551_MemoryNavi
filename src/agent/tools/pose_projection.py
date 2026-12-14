"""Measure map-point distance or ground a selected RGB region using its depth."""

from __future__ import annotations

import json
import math
import sys

if __name__ != "__main__":
    import base64
    from agno.media import Image
    from agno.tools.function import ToolResult
    from ..ros_transport import run_ros_json


async def pose_projection(
    x: float | None = None,
    y: float | None = None,
    observation_id: int | None = None,
    bbox: list[float] | None = None,
    standoff: float = 0.60,
    image_id: str | None = None,
) -> dict | ToolResult:
    """Measure the distance to a map point or a visible surface with aligned depth.

    Args:
        x: Map coordinate in metres.
        y: Map coordinate in metres.
        image_id: Latest original camera frame for a box measurement.
        observation_id: Numeric frame reference if image_id is unavailable.
        bbox: Visible object box [left, top, right, bottom] on a 0 to 1000 scale.
        standoff: Desired distance in metres to the selected surface.
    """
    request = {"x": x, "y": y}
    if bbox is not None:
        request = dict(observation_id=observation_id, bbox=bbox, standoff=standoff, image_id=image_id)
    result = await run_ros_json("pose_projection", request)
    if result.get("status") == "error":
        return result
    if bbox is not None:
        images = result.pop("images")
        return ToolResult(
            content=json.dumps(result),
            images=[Image(content=base64.b64decode(data), mime_type="image/jpeg") for data in images],
        )
    return result


def project_ros(x=None, y=None, observation_id=None, bbox=None, standoff=0.60, image_id=None):
    if bbox is not None:
        if __package__:
            from .observation_geometry import project_observation
        else:
            from observation_geometry import project_observation
        return project_observation(observation_id, bbox, standoff, image_id=image_id)
    import rclpy
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient("agno_pose_projection")
    obs = client.observe()
    pose = pose_xyyaw(obs.pose)
    result = {
        "distance_m": math.hypot(x - pose[0], y - pose[1]),
        "robot_pose": pose,
        "target": [x, y],
        "frame_id": "map",
        "observation_id": obs.observation_id,
    }
    client.close()
    rclpy.shutdown()
    return result


if __name__ == "__main__":
    request = json.load(sys.stdin)
    try:
        result = project_ros(**request)
    except FileNotFoundError:
        result = {
            "status": "error",
            "error": "observation_not_found",
            "image_id": request.get("image_id"),
            "observation_id": request.get("observation_id"),
        }
    except ValueError as exc:
        result = {"status": "error", "error": str(exc)}
    print(json.dumps(result))

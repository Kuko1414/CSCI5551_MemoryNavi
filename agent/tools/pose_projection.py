"""Measure map-point distance or ground a selected RGB region using its depth."""
from __future__ import annotations

import asyncio
import json
import math
import sys

if __name__ != '__main__':
    import base64
    from agno.media import Image
    from agno.tools.function import ToolResult
    from ..ros_transport import SUBPROCESS_OPTIONS, ros_command


ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/pose_projection.py
"""


async def pose_projection(x: float | None = None, y: float | None = None,
                          observation_id: int | None = None,
                          bbox: list[float] | None = None, standoff: float = .60,
                          image_id: str | None = None) -> dict | ToolResult:
    """Measure a known map point, or the visible object selected in a camera frame.

    Args:
        x: Known target x coordinate in the map frame, in metres.
        y: Known target y coordinate in the map frame, in metres.
        observation_id: Camera frame ID returned by get_observation. Required
            with bbox unless image_id is supplied; resolves in the current
            capture session and episode only.
        image_id: Globally unique image reference returned by get_observation.
            Preferred for bbox projection; depth and pose come from that frame.
        bbox: Object box [left, top, right, bottom], normalized to 0..1000.
            Select the visible target in the returned RGB image. The central
            region must lie on that object's surface, not floor/background.
        standoff: Desired distance to the selected visible surface, default .60 m.

    Returns:
        distance_m, robot_pose [x, y, yaw], target [x, y], frame_id and
        observation_id from the current ROS observation. Map and odom coincide
        in this project. This is planar
        Map x/y measures Euclidean distance. bbox measures horizontal distance
        from robot center to an aligned-depth surface point, and returns a
        computed approach_target {x,y} for navigate_to. It is not an instance
        boundary score. Reobserve and remeasure after moving; do not estimate
        metres from RGB size or substitute room-waypoint/lidar-sector distance.
        RGB-D results include the original image with the selected box and a
        crop. Read the crop: the distance is to THAT surface, even if you
        selected a wall or floor instead of the intended object.
        The tool does not move, turn or stop the robot.
    """
    process = await asyncio.create_subprocess_exec(
        *ros_command('agent/tools/pose_projection.py', ROS_COMMAND),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        **SUBPROCESS_OPTIONS,
    )
    request = {'x': x, 'y': y}
    if bbox is not None:
        request = dict(observation_id=observation_id, bbox=bbox, standoff=standoff,image_id=image_id)
    stdout, _ = await process.communicate(json.dumps(request).encode())
    result = json.loads(stdout)
    if result.get('status')=='error':return result
    if bbox is not None:
        images = result.pop('images')
        return ToolResult(content=json.dumps(result),images=[
            Image(content=base64.b64decode(data),mime_type='image/jpeg') for data in images])
    return result


def project_ros(x=None, y=None, observation_id=None, bbox=None, standoff=.60,image_id=None):
    if bbox is not None:
        if __package__:
            from .observation_geometry import project_observation, projection_images
        else:
            from observation_geometry import project_observation, projection_images
        result = project_observation(observation_id, bbox, standoff,image_id=image_id)
        return {**result, 'images':projection_images(observation_id,bbox,image_id=result['image_id']),
                'image_order':['bbox_on_original','selected_region']}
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
    request=json.load(sys.stdin)
    try:result=project_ros(**request)
    except FileNotFoundError:result={'status':'error','error':'observation_not_found','image_id':request.get('image_id'),'observation_id':request.get('observation_id')}
    except ValueError as exc:result={'status':'error','error':str(exc)}
    print(json.dumps(result))

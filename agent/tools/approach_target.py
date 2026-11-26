"""Ground a selected target and drive to a camera-facing standpoint."""
import json
import math

from agno.tools.function import ToolResult
from spatial_memory.approach import boundary_distance

from ..ros_transport import run_ros_json
from ..task_state import CURRENT_TASK
from .get_observation import ROS_COMMAND, get_observation
from .motion_geometry import MIN_STEP_M
from .navigate_to import navigate_to


def _short_step_reaches_range(pose, bounds, distance):
    x, y, yaw = pose
    next_xy = [x + MIN_STEP_M * math.cos(yaw), y + MIN_STEP_M * math.sin(yaw)]
    return boundary_distance(next_xy, bounds) <= distance < boundary_distance([x, y], bounds)


async def approach_target(object_id: str | None = None, image_id: str | None = None,
                          bbox: list[float] | None = None,
                          within_distance_m: float | None = None) -> ToolResult:
    """Approach a known object by its authorized ID or a visible object by its image box.

    Use object_id directly when a matching object is in room_memory. This tool
    plans and executes across rooms from the current pose. For visual
    exploration, use the latest observed image_id and an original-image bbox
    [left,top,right,bottom] in 0..1000. Choose one form. The robot computes a
    free standpoint, moves, stops, and returns a new front image for confirmation.
    For a known object, distance_to_memory_boundary_m is the horizontal distance
    from the capture pose to that object's authorized snapshot bounds.

    Args:
        object_id: Authorized snapshot object ID.
        image_id: Latest observed image ID for an object without an authorized ID.
        bbox: Original-image box in 0..1000 for that visible object.
        within_distance_m: When the task asks for a specific distance from an
            authorized object, pass that distance. The robot can stop for a
            front image within this range while facing the object. Check the
            measured distance and confirm the identity in the image to finish.
    """
    state = CURRENT_TASK.get()
    if object_id is not None and image_id is None and bbox is None:
        if state is None or state.result.policy == 'development':
            from .room_memory import _load_memory
            obj = _load_memory()['objects'].get(object_id)
        else:
            view = state.memory_view
            obj = view.store.objects.get(object_id) if view and view.policy != 'task_only' else None
            if obj and obj['room_id'] not in view.selected and view.selected != set(view.store.rooms):
                obj = None
        if obj is None:
            return ToolResult(content='{"status":"object_not_in_view"}')
        target = dict(aabb=obj.get('geometry', {}).get('aabb'), source_ref=object_id)
    elif object_id is None and image_id and bbox is not None:
        if within_distance_m is not None:
            return ToolResult(content='{"status":"distance_requires_authorized_object"}')
        if state:
            latest = {slot['metadata']['image_id'] for slot in state.context.observations}
            frame = state.frames.get(image_id, {})
            if image_id not in latest or image_id not in state.sent_images or frame.get('motion_generation') != state.motion_generation:
                return ToolResult(content='{"status":"fresh_observation_required"}')
        target = dict(image_id=image_id, bbox=bbox)
    else:
        return ToolResult(content='{"status":"select_object_or_image_box"}')

    if within_distance_m is not None:
        if not math.isfinite(within_distance_m) or within_distance_m <= 0:
            return ToolResult(content='{"status":"invalid_approach_distance"}')
        target['within_distance_m'] = within_distance_m

    bounds = target.get('aabb')
    initial_pose = state.context.last_pose if state else None
    range_given = state is not None and within_distance_m is not None and bounds is not None
    local_only = (range_given and initial_pose is not None
                  and _short_step_reaches_range(initial_pose, bounds, within_distance_m))
    if local_only:
        motion = dict(status='local_range_adjustment', arrived=False)
        last_pose = initial_pose
    else:
        script = 'scripts/robot_geometry.py'
        command = ROS_COMMAND.replace('agent/tools/get_observation.py', script)
        motion = await run_ros_json(script, command, dict(operation='approach', target=target))
        last_pose = motion.get('pose')
    if range_given and last_pose is not None and (local_only or
            _short_step_reaches_range(last_pose, bounds, within_distance_m)):
        adjustment = await state.tool_hook('navigate_to', navigate_to,
                                           {'direction': 'front', 'distance': MIN_STEP_M})
        motion['range_adjustment'] = {key: adjustment[key] for key in ('status', 'reason', 'pose')
                                      if key in adjustment}
    # Register the post-motion capture with the same finish/image lifecycle as a front observation.
    frame = (await state.tool_hook('get_observation', get_observation, {'direction':'front'})
             if state else await get_observation('front'))
    observed = json.loads(frame.content)
    pose = observed.get('pose')
    if pose is not None and bounds is not None:
        motion['distance_to_memory_boundary_m'] = boundary_distance(pose[:2], bounds)
        if within_distance_m is not None:
            motion['requested_distance_m'] = within_distance_m
            motion['within_requested_distance'] = motion['distance_to_memory_boundary_m'] <= within_distance_m
    return ToolResult(content=json.dumps({**motion, 'image_id':observed.get('image_id'),
                                          'observation_id':observed.get('observation_id'),
                                          'pose':observed.get('pose'), 'observation':observed}),
                      images=frame.images)

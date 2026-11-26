"""Ground a selected target and drive to a camera-facing standpoint."""
import json
import math

from agno.tools.function import ToolResult
from spatial_memory.approach import boundary_distance

from ..ros_transport import run_ros_json
from ..task_state import CURRENT_TASK
from .get_observation import ROS_COMMAND, get_observation
from .motion_geometry import MAX_STEP_M, MIN_STEP_M, XY_TOLERANCE_M, local_target
from .navigate_to import navigate_to


def _forward_distance_to_range(pose, bounds, distance):
    if boundary_distance(pose[:2], bounds) <= distance:
        return None

    def reaches(step):
        target = local_target(pose, 'front', step)['target']
        return boundary_distance(target, bounds) <= distance - XY_TOLERANCE_M

    if reaches(MIN_STEP_M):
        return MIN_STEP_M
    if not reaches(MAX_STEP_M):
        return None
    lower, upper = MIN_STEP_M, MAX_STEP_M
    while upper - lower > XY_TOLERANCE_M:
        middle = (upper + lower) / 2
        if reaches(middle):
            upper = middle
        else:
            lower = middle
    return upper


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
            authorized object, pass that distance to constrain candidate
            viewpoints. Check the measured distance and the latest image before finishing.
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
    has_range = bounds is not None and within_distance_m is not None
    step = (_forward_distance_to_range(initial_pose, bounds, within_distance_m)
            if has_range and initial_pose is not None else None)
    if step is not None:
        motion = dict(status='local_approach', arrived=False, start_pose=initial_pose)
    else:
        script = 'scripts/robot_geometry.py'
        command = ROS_COMMAND.replace('agent/tools/get_observation.py', script)
        motion = await run_ros_json(script, command, dict(operation='approach', target=target))
        pose = motion.get('pose')
        if has_range and pose is not None:
            step = _forward_distance_to_range(pose, bounds, within_distance_m)
    if step is not None:
        adjustment = await navigate_to(direction='front', distance=step)
        motion['range_adjustment'] = {k: adjustment[k] for k in ('status', 'reason', 'pose') if k in adjustment}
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

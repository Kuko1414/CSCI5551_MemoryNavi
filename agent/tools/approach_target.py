"""Ground a selected target and drive to a camera-facing standpoint."""
import json

from agno.tools.function import ToolResult

from ..ros_transport import run_ros_json
from ..task_state import CURRENT_TASK
from .get_observation import ROS_COMMAND, get_observation


async def approach_target(object_id: str | None = None, image_id: str | None = None,
                          bbox: list[float] | None = None) -> ToolResult:
    """Approach a known object by its authorized ID or a visible object by its image box.

    Use object_id directly when a matching object is in room_memory. For visual
    exploration, use the latest observed image_id and an original-image bbox
    [left,top,right,bottom] in 0..1000. Choose one form. The robot computes a
    free standpoint, moves, stops, and returns a new front image for confirmation.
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
        if state:
            latest = {slot['metadata']['image_id'] for slot in state.context.observations}
            frame = state.frames.get(image_id, {})
            if image_id not in latest or image_id not in state.sent_images or frame.get('motion_generation') != state.motion_generation:
                return ToolResult(content='{"status":"fresh_observation_required"}')
        target = dict(image_id=image_id, bbox=bbox)
    else:
        return ToolResult(content='{"status":"select_object_or_image_box"}')

    script = 'scripts/robot_geometry.py'
    command = ROS_COMMAND.replace('agent/tools/get_observation.py', script)
    motion = await run_ros_json(script, command, dict(operation='approach', target=target))
    # Register the post-motion capture with the same finish/image lifecycle as a front observation.
    frame = (await state.tool_hook('get_observation', get_observation, {'direction':'front'})
             if state else await get_observation('front'))
    observed = json.loads(frame.content)
    return ToolResult(content=json.dumps({**motion, 'image_id':observed.get('image_id'),
                                          'observation_id':observed.get('observation_id'),
                                          'pose':observed.get('pose'), 'observation':observed}),
                      images=frame.images)

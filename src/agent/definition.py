"""Qwen navigation instructions and the eight tools available to the robot."""
import os

from agno.agent import Agent
from agno.models.openai.like import OpenAILike

from .task_state import CURRENT_TASK
from .tools.approach_target import approach_target
from .tools.check_occupation import check_occupation
from .tools.get_observation import get_observation
from .tools.navigate_to import navigate_to
from .tools.pose_projection import pose_projection
from .tools.query_memory import RoomMemoryTools
from .tools.recover_navigation import recover_navigation
from .tools.stop import stop_function


INSTRUCTIONS = """
You control a mobile robot in a furnished apartment. Use one native tool call per turn.
Use the task, room_memory, task_progress and current camera images to decide what to do.

For a matching object in room_memory, first call approach_target(object_id=...).
It plans a cross-room route to a free viewpoint and returns a new front image.
Use query_room_memory to resolve ambiguity. The selective policy can expand one room at a time.
For an object visible without a memory ID, use approach_target(image_id=..., bbox=...)
with the original image and coordinates in the range 0 to 1000.
Explore public waypoints with navigate_to(x=..., y=...). Object centers are occupied.
After a blocked route, inspect the actual pose and try another waypoint or recover_navigation().

Use the latest stopped view to identify the requested object in the requested room.
If the current image predates a movement or a doorway scan, call get_observation(direction="front").
If the object is cropped or too small, use navigate_to(photo_step="farther") or
navigate_to(photo_step="closer") once to adjust the framing by 0.20 m.
As soon as the target is recognizable, call stop(enabled=false, finish=true,
outcome="completed", image_id=..., report=...). Cite the latest original image ID.
Briefly describe the visible identifying features in English. When blocked or out of
useful actions, end with stop(enabled=false, finish=true, outcome="incomplete", report=...).
"""


class NavigationModel(OpenAILike):
    """Refresh the room view and camera images on every model turn."""

    def _format_all_messages(self, messages, compress_tool_results=False):
        formatted = super()._format_all_messages(messages, compress_tool_results)
        return CURRENT_TASK.get().model_messages(formatted)


def create_agent(state):
    return Agent(
        model=NavigationModel(
            id=os.getenv("QWEN_MODEL", "qwen3.6-35b-a3b"),
            base_url=os.getenv("QWEN_BASE_URL", "http://127.0.0.1:8011/v1"),
            api_key=os.getenv("QWEN_API_KEY") or "local",
            request_params={"parallel_tool_calls": False},
            max_completion_tokens=32768,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            timeout=1200,
            max_retries=0,
            retries=0,
        ),
        instructions=INSTRUCTIONS,
        tools=[
            get_observation, approach_target, navigate_to, recover_navigation,
            stop_function(), pose_projection, check_occupation, RoomMemoryTools(),
        ],
        tool_hooks=[state.tool_hook],
        store_media=False,
        telemetry=False,
        retries=0,
    )

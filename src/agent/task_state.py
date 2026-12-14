"""State shared by the navigation model, the camera and the motion tools."""
from contextvars import ContextVar
from dataclasses import dataclass
import json

from agno.tools.function import ToolResult

from .config import MAX_REQUESTS
from .context_window import ContextWindow

CURRENT_TASK = ContextVar("navigation_task", default=None)


@dataclass
class TaskResult:
    status: str
    report: str
    confirmation_image_id: str | None = None


class TaskState:
    def __init__(self):
        self.remaining = MAX_REQUESTS
        self.memory_view = None
        self.context = ContextWindow()
        self.frames = {}
        self.sent_images = set()
        self.motion_generation = 0
        self.photo_step_used = False
        self.navigation_goal = None
        self.last_navigation_failure = None
        self.finish = None

    def model_messages(self, messages):
        if not self.remaining:
            raise RuntimeError("Model request limit reached.")
        self.remaining -= 1
        self.sent_images.update(self.frames)
        fresh = any(frame["motion_generation"] == self.motion_generation
                    for frame in self.frames.values())
        return self.context.assemble(messages, self.memory_view.payload(), self.remaining, fresh)

    async def tool_hook(self, name, function, arguments):
        print(f"Running {name}", flush=True)
        result = await function(**arguments)
        if name == "query_room_memory":
            return ToolResult(content=json.dumps(result, ensure_ascii=False))

        data = getattr(result, "content", result)
        if isinstance(data, str):
            data = json.loads(data)
        if data.get("pose") is not None:
            self.context.last_pose = data["pose"]
            if self.memory_view:
                self.memory_view.update_pose(data["pose"])

        images = getattr(result, "images", None)
        if name == "get_observation" and images:
            # A doorway scan returns to the original heading after taking both photos.
            generation = -1 if data["direction"] == "doorway" else self.motion_generation
            frames = data.get("frames", [data])
            self.frames = {f["image_id"]: dict(f, motion_generation=generation) for f in frames}
            self.sent_images.clear()
            self.context.observe(frames, images)
        elif name == "pose_projection" and images and data["image_id"] in self.frames:
            self.context.project(self.frames[data["image_id"]], images)
        elif name in ("navigate_to", "approach_target"):
            if name == "approach_target":
                goal = data.get("goal_pose")
                self.navigation_goal = goal[:2] if goal else None
            elif arguments.get("x") is not None and arguments.get("y") is not None:
                self.navigation_goal = [arguments["x"], arguments["y"]]
            if data.get("arrived"):
                self.last_navigation_failure = self.navigation_goal = None
            else:
                self.last_navigation_failure = dict(tool=name, arguments=arguments, result=data)
        return result

    async def record_finish(self, result, outcome, observation_id, image_id, report):
        """Only a frame seen at the current stopped pose can be submitted."""
        if image_id is None:
            image_id = next((key for key, frame in self.frames.items()
                             if frame["observation_id"] == observation_id), None)
        frame = self.frames.get(image_id)
        valid = (image_id in self.sent_images and
                 frame["motion_generation"] == self.motion_generation and
                 frame["episode"] == result["episode"] and
                 frame["capture_session_id"] == result["capture_session_id"] and
                 observation_id in (None, frame["observation_id"]))
        if outcome == "completed" and not valid:
            return dict(finish_rejected="invalid_confirmation",
                        reason="Take a fresh front view and cite its image_id.")
        self.finish = dict(outcome=outcome, report=report,
                           confirmation_image_id=image_id if valid else None,
                           confirmation_observation_id=frame["observation_id"] if valid else None)

"""Run one task and park the robot when it ends."""
import asyncio

from spatial_memory.memory import MemoryView
from spatial_memory.snapshot import Snapshot

from .config import PROJECT_DIR, TASK_SECONDS
from .definition import create_agent
from .task_state import CURRENT_TASK, TaskResult, TaskState
from .tools.get_observation import get_observation
from .tools.stop import stop


async def _run(task, policy):
    state = TaskState()
    token = CURRENT_TASK.set(state)
    try:
        async with asyncio.timeout(TASK_SECONDS):
            snapshot = Snapshot(PROJECT_DIR / "assets/memory")
            await state.tool_hook("get_observation", get_observation, {"direction": "front"})
            if not state.frames:
                return TaskResult("failed", "No camera image received from Webots.")

            state.memory_view = MemoryView(snapshot, policy, task, state.context.last_pose)
            agent = create_agent(state)
            async with agent.model.get_async_client():
                output = await agent.arun(task, stream=False)
            if state.finish:
                return TaskResult(state.finish["outcome"], state.finish["report"],
                                  state.finish["confirmation_image_id"])
            if not state.remaining:
                return TaskResult("incomplete", "Model request limit reached.")
            return TaskResult("incomplete", str(output.content or "The agent ended without a photo."))
    except TimeoutError:
        return TaskResult("incomplete", "Navigation timed out.")
    finally:
        CURRENT_TASK.reset(token)
        await stop(enabled=False)


def start_task(task: str, policy: str = "selective") -> TaskResult:
    """Navigate from the current pose using task_only, complete or selective memory."""
    return asyncio.run(_run(task, policy))

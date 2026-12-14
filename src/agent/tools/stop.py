"""Stop through the simulator's motor-enable service and report its state."""

from __future__ import annotations

import json
import sys
from typing import Literal

if __name__ != "__main__":
    from ..ros_transport import run_ros_json


async def stop(
    enabled: bool = False,
    finish: bool = False,
    report: str = "",
    outcome: Literal["completed", "incomplete"] = "incomplete",
    observation_id: int | None = None,
    image_id: str | None = None,
) -> dict:
    """Stop the robot and optionally submit the final photograph.

    Args:
        enabled: Use false to disable motion.
        finish: End this task after stopping.
        report: Describe the target and its visible features in English.
        outcome: Use completed when the target is confirmed, otherwise incomplete.
        image_id: ID of the latest stationary view after the last movement.
        observation_id: Numeric frame reference if image_id is unavailable.
    """
    if finish and enabled:
        raise ValueError("finish_requires_disabled_motion")
    if outcome not in ("completed", "incomplete"):
        raise ValueError("invalid_finish_outcome")
    result = await run_ros_json("stop", enabled)
    if finish and result.get("status") == "stopped" and result.get("motion_enabled") is False:
        from ..task_state import CURRENT_TASK

        state = CURRENT_TASK.get()
        if state is not None:
            rejection = await state.record_finish(result, outcome, observation_id, image_id, report)
            if rejection is not None:
                return {**result, "task_finished": False, **rejection}
            observation_id = state.finish["confirmation_observation_id"]
            image_id = state.finish["confirmation_image_id"]
        result.update(
            task_finished=True,
            report=report,
            outcome=outcome,
            confirmation_observation_id=observation_id,
            confirmation_image_id=image_id,
        )
    return result


def finish_stop(fc):
    """Use Agno's native per-call stop flag after the motor command completes."""
    finished = isinstance(fc.result, dict) and fc.result.get("task_finished") is True
    fc.function.stop_after_tool_call = finished
    fc.function.show_result = finished


def stop_function(entrypoint=stop):
    from agno.tools.function import Function

    function = Function.from_callable(entrypoint)
    function.post_hook = finish_stop
    return function


def stop_ros(enabled):
    import rclpy
    from action_msgs.srv import CancelGoal
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient("agno_stop")
    try:
        try:
            client.set_motion(enabled)
        except TimeoutError:
            if enabled:
                raise
            client.set_motion(False)
        if not enabled:
            for action in ("/navigate_to_pose", "/backup", "/drive_on_heading", "/spin"):
                cancel = client.create_client(CancelGoal, action + "/_action/cancel_goal")
                try:
                    client.service(cancel, CancelGoal.Request())
                except TimeoutError:
                    client.service(cancel, CancelGoal.Request())
                finally:
                    client.destroy_client(cancel)
        obs = client.await_stationary(client.get_clock().now().nanoseconds)
        return {
            "status": "enabled" if enabled else "stopped",
            "motion_enabled": enabled,
            "pose": pose_xyyaw(obs.pose),
            "velocity": {"linear": obs.velocity.linear.x, "angular": obs.velocity.angular.z},
            "observation_id": obs.observation_id,
            "episode": obs.episode,
            "capture_session_id": client.observation_metadata(obs)["capture_session_id"],
        }
    finally:
        client.close()
        rclpy.shutdown()


if __name__ == "__main__":
    print(json.dumps(stop_ros(json.load(sys.stdin))))

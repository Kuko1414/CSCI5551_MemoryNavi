"""Navigate from the current pose to a map point with Nav2 speed limits."""

from __future__ import annotations

import json
import math
import sys
from typing import Literal

if __name__ != "__main__":
    from ..ros_transport import run_ros_json
    from .motion_geometry import (
        compute_path,
        local_target,
        read_motion_geometry,
        standpoint_free,
        XY_TOLERANCE_M,
        YAW_TOLERANCE_RAD,
    )
    from .body_geometry import read_body_scan
    from .get_observation import _spin_ros
else:
    from motion_geometry import (
        compute_path,
        local_target,
        read_motion_geometry,
        standpoint_free,
        XY_TOLERANCE_M,
        YAW_TOLERANCE_RAD,
    )
    from body_geometry import read_body_scan
    from get_observation import _spin_ros


async def navigate_to(
    x: float | None = None,
    y: float | None = None,
    linear: float = 0.15,
    direction: Literal[
        "front", "front_left", "left", "back_left", "back", "back_right", "right", "front_right"
    ]
    | None = None,
    distance: float = 0.4,
    photo_step: Literal["closer", "farther"] | None = None,
) -> dict:
    """Move to a map waypoint, take a short step or adjust the camera view.

    Args:
        x: Map waypoint x in metres. Use approach_target for an object ID.
        y: Map waypoint y in metres.
        linear: Speed of a local step in metres per second, up to 0.15.
        direction: Local direction relative to the robot. Use back to reverse.
        distance: Local travel distance in metres, up to 0.6.
        photo_step: Use alone once per task. Move 0.20 m closer if the target
            is small or farther if cropped. Inspect the resulting front view.
    """
    from ..task_state import CURRENT_TASK

    state = CURRENT_TASK.get()
    straight_step = direction in ("front", "back") or (direction is None and (x is None or y is None))
    if state and state.photo_step_used and (photo_step or straight_step):
        return dict(
            arrived=False,
            status="photo_step_already_used",
            reason="Inspect the last stopped image and report what you can identify.",
        )
    if photo_step is not None:
        if state is None or x is not None or y is not None or direction is not None:
            return dict(arrived=False, status="use_photo_step_alone")
        state.photo_step_used = True
        direction = "back" if photo_step == "farther" else "front"
        distance = 0.20
    waypoint = x is not None and y is not None and direction is None
    if state and state.memory_view and waypoint:
        # Object centers are usually inside obstacles.
        view = state.memory_view
        for rid in view.selected:
            for obj in view.store.rooms[rid]["objects"]:
                if math.dist(obj["position"][:2], (x, y)) <= 0.015:
                    return dict(
                        arrived=False,
                        status="object_center",
                        object_id=obj["id"],
                        reason="Use approach_target with this object_id to compute a free standpoint.",
                    )
    payload = {
        "x": x,
        "y": y,
        "linear": min(0.15, linear),
        "direction": direction,
        "distance": distance,
    }
    previous = state.context.failed_waypoints.get((x, y)) if state and waypoint else None
    if previous:
        payload["verify_path"] = True
        if previous["status"] not in ("goal_occupied", "no_path"):
            payload["failed_poses"] = [
                pose for pose in (previous.get("start_pose"), previous.get("pose")) if pose
            ]
    result = await run_ros_json("navigate_to", payload)
    if (
        state
        and (photo_step or waypoint or not result.get("arrived"))
        and result.get("status") != "no_new_route_evidence"
    ):
        from .get_observation import get_observation

        frame = await state.tool_hook("get_observation", get_observation, {"direction": "front"})
        observation = json.loads(frame.content)
        result["observation"] = observation
        pose = observation.get("pose")
        if pose is not None:
            result.update(pose=pose, observation_id=observation.get("observation_id"))
            if result.get("target") is not None:
                distance_to_target = math.dist(pose[:2], result["target"])
                result["distance_to_target_m"] = distance_to_target
                result["arrived"] = result.get("arrived", False) and distance_to_target <= XY_TOLERANCE_M
    if state and waypoint:
        if result.get("arrived"):
            state.context.failed_waypoints.pop((x, y), None)
        elif result.get("status") != "no_new_route_evidence":
            state.context.failed_waypoints[x, y] = dict(
                target=[x, y],
                status=result.get("status"),
                reason=result.get("reason"),
                start_pose=result.get("start_pose"),
                pose=result.get("pose"),
            )
    return result


def _drive(client, distance, speed, reverse):
    from nav2_msgs.action import BackUp, DriveOnHeading
    from rclpy.action import ActionClient

    action_type, topic = (BackUp, "/backup") if reverse else (DriveOnHeading, "/drive_on_heading")
    action = ActionClient(client, action_type, topic)
    handle = None
    try:
        action.wait_for_server(timeout_sec=5.0)
        goal = action_type.Goal()
        goal.target.x, goal.speed = float(distance), float(speed)
        goal.time_allowance.sec = 30 if reverse else math.ceil(distance / speed) + 5
        client.set_motion(True)
        handle = client.wait(action.send_goal_async(goal), 5.0)
        response = client.wait(
            handle.get_result_async(), goal.time_allowance.sec + 10.0, simulation_time=True
        )
        return dict(status=response.status, arrived=response.status == 4)
    finally:
        client.stop()
        if handle is not None:
            client.wait(handle.cancel_goal_async(), 3.0)
        action.destroy()


def _local_ros(client, start, computation, linear):
    from room_memory.ros_client import pose_xyyaw

    reverse = computation["reverse"]
    actions = []
    if not reverse:
        turn = (
            math.atan2(computation["target"][1] - start[1], computation["target"][0] - start[0]) - start[2]
        )
        turn = math.atan2(math.sin(turn), math.cos(turn))
        if abs(turn) > YAW_TOLERANCE_RAD:
            rotation = _spin_ros(client, turn)
            actions.append(
                dict(
                    action="spin", nav2_status=rotation["status"], start_pose=start, requested_turn_rad=turn
                )
            )
            if rotation["status"] != 4:
                return (
                    {
                        **rotation,
                        "arrived": False,
                        "reason": rotation.get("reason", "nav2_spin_not_completed"),
                        "actions": actions,
                    },
                    computation,
                    linear,
                )
    pose = pose_xyyaw(client.await_stationary(client.get_clock().now().nanoseconds).pose)
    if actions:
        actions[-1].update(
            pose=pose,
            actual_distance_m=math.dist(start[:2], pose[:2]),
            actual_turn_rad=math.atan2(math.sin(pose[2] - start[2]), math.cos(pose[2] - start[2])),
        )
    body, scan = read_body_scan(client)
    sweep = body.options(scan, pose, computation["planned_distance_m"])["back" if reverse else "front"]
    distance = sweep["planned_distance_m"]
    computation = {
        **computation,
        "target": sweep["target"],
        "planned_distance_m": distance,
        "body_sweep": sweep,
        "reason": "current_lidar_body_sweep",
    }
    linear = min(linear, sweep["stopping_speed_m_s"])
    if distance <= 0 or linear <= 0:
        return (
            dict(status=6, arrived=False, reason="no_measured_body_travel", actions=actions),
            computation,
            linear,
        )
    result = _drive(client, distance, linear, reverse)
    actions.append(
        dict(
            action="backup" if reverse else "drive_on_heading",
            nav2_status=result["status"],
            start_pose=pose,
            requested_distance_m=distance,
            linear_m_s=linear,
        )
    )
    return {**result, "actions": actions}, computation, linear


def _goal_occupied(client, goal):
    return not standpoint_free(read_motion_geometry(client), goal)


def navigate_ros(
    x=None, y=None, linear=0.15, direction=None, distance=0.4, verify_path=False, failed_poses=()
):
    import rclpy
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient("agno_navigation")
    client.stop()
    initial = client.observe()
    start = pose_xyyaw(initial.pose)
    computation = {}
    local = direction is not None or x is None or y is None
    try:
        if local:
            computation = local_target(start, direction or "front", distance)
            try:
                result, computation, linear = _local_ros(client, start, computation, linear)
            except (TimeoutError, RuntimeError) as exc:
                result = dict(status="error", arrived=False, reason=str(exc))
            x, y = computation["target"]
        else:
            tree = "/project/config/navigate_body.xml"
            goal_yaw = math.atan2(y - start[1], x - start[0])
            try:
                if _goal_occupied(client, [x, y, goal_yaw]):
                    result = dict(status="goal_occupied", arrived=False, reason="collision_point")
                elif any(math.dist(start[:2], pose[:2]) <= XY_TOLERANCE_M for pose in failed_poses):
                    result = dict(
                        status="no_new_route_evidence",
                        arrived=False,
                        reason="Current position matches the previous failed attempt. Recover locally, choose a new waypoint, or finish incomplete.",
                    )
                elif verify_path and not compute_path(client, start, (x, y)):
                    result = dict(
                        status="no_path", arrived=False, reason="aborted_waypoint_still_has_no_path"
                    )
                else:
                    result = client.navigate([x, y, goal_yaw], behavior_tree=tree, simulation_time=True)
            except (TimeoutError, RuntimeError) as exc:
                result = dict(status="error", arrived=False, reason=str(exc))
        obs = client.await_stationary(client.get_clock().now().nanoseconds) if local else client.observe()
        pose = pose_xyyaw(obs.pose)
        if result.get("actions") and "pose" not in result["actions"][-1]:
            action = result["actions"][-1]
            action.update(
                pose=pose,
                actual_distance_m=math.dist(action["start_pose"][:2], pose[:2]),
                actual_turn_rad=math.atan2(
                    math.sin(pose[2] - action["start_pose"][2]), math.cos(pose[2] - action["start_pose"][2])
                ),
            )
        distance_to_target = math.hypot(x - pose[0], y - pose[1])
        result["arrived"] = result["arrived"] and distance_to_target <= XY_TOLERANCE_M
    finally:
        client.close()
        rclpy.shutdown()
    return {
        **result,
        "start_pose": start,
        "target": [x, y],
        "pose": pose,
        "navigation_mode": "lidar_local" if local else "global_route",
        "distance_to_target_m": distance_to_target,
        "frame_id": "map",
        "observation_id": obs.observation_id,
    }


if __name__ == "__main__":
    print(json.dumps(navigate_ros(**json.load(sys.stdin))))

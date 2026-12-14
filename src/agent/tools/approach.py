"""Choose a reachable camera pose for the selected target and execute it with Nav2."""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
from geometry_msgs.msg import PoseStamped
from motion_geometry import read_motion_geometry, standpoint_free
from nav2_msgs.action import ComputePathToPose
from rclpy.action import ActionClient

from spatial_memory.approach import (
    angle_difference,
    boundary_distance,
    landing_path_clear,
    plan_approach,
)
from spatial_memory.frames import default_store, project_depth

from room_memory.ros_client import RosClient, pose_xyyaw


class RosGeometry:
    def __init__(self, geometry_path):
        self.geometry = json.loads(Path(geometry_path).read_text())
        self.client = RosClient("approach")
        # The executor keeps processing feedback while we compare candidate paths.
        self.planner = ActionClient(self.client, ComputePathToPose, "/compute_path_to_pose")
        self.store = default_store()

    def observation(self, save=False):
        obs = self.client.observe()
        meta = self.client.observation_metadata(obs)
        if meta["world_sha256"] != self.geometry["world_sha256"]:
            raise ValueError("world_version_mismatch")
        if save:
            rgb = np.frombuffer(obs.rgb.data, np.uint8).reshape(obs.rgb.height, obs.rgb.width, 3)
            depth = np.frombuffer(obs.depth.data, "<f4").reshape(obs.depth.height, obs.depth.width)
            meta = self.store.put(rgb, depth, meta)
        return obs, meta

    def compute_path(self, start, goal, timeout_s=10.0):
        action = self.planner
        handle = None
        try:
            if not action.wait_for_server(timeout_sec=min(3.0, timeout_s)):
                return {"status": "unavailable", "reason": "planner_unavailable"}
            request = ComputePathToPose.Goal()
            request.planner_id = "GridBased"
            request.use_start = True
            for name, p in [("start", start), ("goal", goal)]:
                msg = PoseStamped()
                msg.header.frame_id = "map"
                msg.header.stamp = self.client.get_clock().now().to_msg()
                msg.pose.position.x = float(p[0])
                msg.pose.position.y = float(p[1])
                msg.pose.orientation.z = math.sin(p[2] / 2)
                msg.pose.orientation.w = math.cos(p[2] / 2)
                setattr(request, name, msg)
            handle = self.client.wait(action.send_goal_async(request), min(5.0, timeout_s))
            if not handle.accepted:
                return {"status": "rejected", "reason": "planner_goal_rejected"}
            response = self.client.wait(handle.get_result_async(), min(10.0, timeout_s))
            if response.status != 4:
                return {"status": "failed", "reason": "nav2_status_" + str(response.status)}
            path = [
                [p.pose.position.x, p.pose.position.y, pose_xyyaw(p)[2]]
                for p in response.result.path.poses
            ]
            if not landing_path_clear(path, goal, self.geometry):
                return {"status": "rejected", "reason": "collision_point"}
            return {"status": "succeeded", "path": path}
        except TimeoutError:
            if handle is not None:
                self.client.wait(handle.cancel_goal_async(), 2.0)
            return {"status": "timeout", "reason": "planner_timeout"}

    def plan(self, target):
        obs, meta = self.observation()
        current = pose_xyyaw(obs.pose)
        if target.get("image_id"):
            capture, _, depth = self.store.load(image_id=target["image_id"], current_only=True)
            image_id = capture["image_id"]
            grounded = project_depth(capture, depth, target["bbox"])
            target = {
                "surface_point": grounded["surface_point"],
                "source_ref": {"image_id": image_id, "bbox": target["bbox"]},
            }
        checks = read_motion_geometry(self.client)
        camera = {
            "k": meta["camera_info"]["k"],
            "width": meta["width"],
            "height": meta["height"],
            "base_z": meta["robot_pose"]["position"][2],
        }
        free = lambda p: standpoint_free(checks, p)
        result = plan_approach(target, current, self.geometry, camera, self.compute_path, free)
        result["current_pose"] = current
        result["observation_image_id"] = meta["image_id"]
        result["footprint_check"] = "native_global_and_available_local_costmap"
        return result

    def execute(self, goal, wall_timeout_s=180.0, observation_target=None):
        if len(goal) != 3 or not all(math.isfinite(float(v)) for v in goal):
            raise ValueError("goal_requires_x_y_yaw")
        start = time.monotonic()
        initial = self.client.observe()
        before = pose_xyyaw(initial.pose)
        stop_at = None
        if observation_target is not None:
            bounds = observation_target["aabb"]
            distance = observation_target["within_distance_m"]
            center = np.mean(bounds, axis=0)
            # Keep the target near the middle of the camera's horizontal view.
            facing_tolerance = math.atan2(initial.camera_info.width / 4, initial.camera_info.k[0])

            def stop_at(pose):
                bearing = math.atan2(center[1] - pose[1], center[0] - pose[0])
                return (
                    abs(angle_difference(bearing, pose[2])) <= facing_tolerance
                    and boundary_distance(pose[:2], bounds) <= distance
                )

        try:
            outcome = self.client.navigate(
                goal,
                timeout=120.0,
                simulation_time=True,
                cancelled=lambda: time.monotonic() - start > wall_timeout_s,
                stop_at=stop_at,
            )
        except (TimeoutError, RuntimeError) as exc:
            outcome = dict(status="error", arrived=False, reason=str(exc))
        obs, meta = self.observation(save=True)
        pose = pose_xyyaw(obs.pose)
        position_error = math.dist(pose[:2], goal[:2])
        yaw_error = abs(angle_difference(pose[2], goal[2]))
        outcome["arrived"] = outcome["arrived"] and position_error <= 0.03 and yaw_error <= 0.05
        return {
            **outcome,
            "goal_pose": goal,
            "start_pose": before,
            "pose": pose,
            "position_error_m": position_error,
            "yaw_error_rad": yaw_error,
            "image_id": meta["image_id"],
            "capture_session_id": meta["capture_session_id"],
            "episode": obs.episode,
            "observation_id": obs.observation_id,
        }

    def close(self):
        self.client.close()


def approach(backend, target):
    plan = backend.plan(target)
    if plan["status"] != "ready":
        attempts = plan.get("attempts", [])
        reason = plan["reason"]
        if reason == "candidate_footprints_blocked" or (
            attempts and all(row.get("reason") == "collision_point" for row in attempts)
        ):
            reason = "collision_point"
        return dict(arrived=False, status=plan["status"], reason=reason)

    goal = plan["goal_pose"]
    # A clear, centered view can be reached before the exact Nav2 goal.
    subject = None
    if target.get("aabb"):
        subject = {"within_distance_m": 1.25, **target}
    result = backend.execute(goal, observation_target=subject)
    result.setdefault("reason", "arrived" if result["arrived"] else "nav2_goal_not_reached")
    return result


if __name__ == "__main__":
    rclpy.init()
    backend = RosGeometry("/project/assets/maps/complete_apartment.public_geometry.json")
    try:
        print(json.dumps(approach(backend, json.load(sys.stdin))))
    except Exception as exc:
        backend.client.stop()
        print(json.dumps(dict(status="error", arrived=False, reason=str(exc))))
    finally:
        backend.close()
        rclpy.shutdown()

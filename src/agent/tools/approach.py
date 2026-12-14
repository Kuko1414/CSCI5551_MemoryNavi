"""Select a reachable camera pose and execute it in Nav2."""

import json
import sys

import rclpy
from room_memory.approach_backend import RosGeometry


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
        backend.stop()
        print(json.dumps(dict(status="error", arrived=False, reason=str(exc))))
    finally:
        backend.close()
        rclpy.shutdown()

"""Nav2 and camera clients with a background ROS executor."""

from __future__ import annotations

import json
import math
import threading
import time

from geometry_msgs.msg import Twist
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from room_memory_interfaces.srv import Observation
from std_srvs.srv import SetBool


class OperationCancelled(RuntimeError):
    pass


def pose_xyyaw(pose):
    p = pose.pose if hasattr(pose, "pose") else pose
    q = p.orientation
    return [
        p.position.x,
        p.position.y,
        math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)),
    ]


class RosClient(Node):
    def __init__(self, name="navigation_client"):
        super().__init__(name, parameter_overrides=[Parameter("use_sim_time", value=True)])
        self.obs = self.create_client(Observation, "/observe")
        self.motion = self.create_client(SetBool, "/set_motion_enabled")
        self.nav = ActionClient(self, NavigateToPose, "/navigate_to_pose")
        self.active_nav = None
        self.nav_state = self.create_client(GetState, "/bt_navigator/get_state")
        self.zero = self.create_publisher(Twist, "/cmd_vel", 10)
        self._runner_executor = MultiThreadedExecutor(num_threads=2)
        self._runner_executor.add_node(self)
        self.thread = threading.Thread(target=self._runner_executor.spin, daemon=True)
        self.thread.start()

    def wait(self, future, timeout, cancelled=lambda: False, simulation_time=False):
        clock = (lambda: self.get_clock().now().nanoseconds / 1e9) if simulation_time else time.monotonic
        deadline = clock() + timeout
        while not future.done():
            if cancelled():
                raise OperationCancelled("cancelled")
            if clock() > deadline:
                raise TimeoutError("ros_operation_timeout")
            time.sleep(0.02)
        return future.result()

    @staticmethod
    def observation_metadata(obs):
        return json.loads(obs.metadata)

    def service(self, client, req, timeout=10.0, cancelled=lambda: False):
        if not client.wait_for_service(timeout_sec=timeout):
            raise TimeoutError("service_unavailable:" + client.srv_name)
        return self.wait(client.call_async(req), timeout, cancelled)

    def set_motion(self, enabled):
        req = SetBool.Request()
        req.data = enabled
        result = self.service(self.motion, req, 3.0)
        if not result.success:
            raise RuntimeError("motion_gate_failed")

    def stop(self):
        self.zero.publish(Twist())
        self.set_motion(False)
        if self.active_nav is not None:
            handle = self.active_nav
            self.active_nav = None
            self.wait(handle.cancel_goal_async(), 3.0)

    def observe(self, cancelled=lambda: False):
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            o = self.service(self.obs, Observation.Request(), 5.0, cancelled)
            if o.ready:
                return o
            time.sleep(0.1)
        raise TimeoutError("sensors_not_ready")

    def await_stationary(self, after_ns, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            obs = self.observe()
            stamp = obs.pose.header.stamp
            if (
                stamp.sec * 1000000000 + stamp.nanosec > after_ns
                and math.hypot(obs.velocity.linear.x, obs.velocity.linear.y) <= 0.025
                and abs(obs.velocity.angular.z) <= 0.08
            ):
                return obs
            time.sleep(0.05)
        raise TimeoutError("fresh_stationary_observation_unavailable")

    def wait_for_navigation(self, timeout=20.0, cancelled=lambda: False):
        ready_deadline = time.monotonic() + timeout
        while time.monotonic() < ready_deadline:
            state = self.service(self.nav_state, GetState.Request(), 5.0, cancelled)
            if state.current_state.id == 3:
                break
            time.sleep(0.2)
        else:
            raise TimeoutError("nav2_not_active")
        if not self.nav.wait_for_server(timeout_sec=20.0):
            raise TimeoutError("nav2_unavailable")

    def navigate(
        self,
        pose,
        timeout=120.0,
        cancelled=lambda: False,
        behavior_tree="",
        simulation_time=False,
        stop_at=None,
    ):
        if cancelled():
            raise OperationCancelled("cancelled")
        self.wait_for_navigation(cancelled=cancelled)
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = "map"
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.behavior_tree = behavior_tree
        goal.pose.pose.position.x = float(pose[0])
        goal.pose.pose.position.y = float(pose[1])
        goal.pose.pose.orientation.z = math.sin(pose[2] / 2)
        goal.pose.pose.orientation.w = math.cos(pose[2] / 2)
        current_pose = None
        stopped_at_view = False

        def feedback(message):
            nonlocal current_pose
            current_pose = message.feedback.current_pose

        def stop_requested():
            nonlocal stopped_at_view
            if cancelled():
                return True
            if (
                stop_at is not None
                and current_pose is not None
                and current_pose.header.frame_id == "map"
            ):
                stopped_at_view = stop_at(pose_xyyaw(current_pose))
            return stopped_at_view

        self.set_motion(True)
        try:
            handle = self.wait(
                self.nav.send_goal_async(goal, feedback_callback=feedback if stop_at else None),
                5.0,
                cancelled,
            )
            if not handle.accepted:
                raise RuntimeError("nav_goal_rejected")
            self.active_nav = handle
            result = self.wait(handle.get_result_async(), timeout, stop_requested, simulation_time)
            self.active_nav = None
            return dict(status=result.status, arrived=result.status == 4)
        except OperationCancelled:
            if not stopped_at_view:
                raise
            return dict(
                status="observation_pose_reached", arrived=False, reason="stopped_for_target_observation"
            )
        finally:
            self.stop()
            self.await_stationary(self.get_clock().now().nanoseconds)

    def close(self):
        self._runner_executor.shutdown(timeout_sec=3.0)
        self.thread.join(timeout=3.0)
        self.destroy_node()


if __name__ == "__main__":
    import rclpy

    rclpy.init()
    client = RosClient("startup")
    try:
        client.obs.wait_for_service(timeout_sec=90.0)
        obs = client.observe()
        client.wait_for_navigation(timeout=60.0)
        print(f"Webots camera {obs.rgb.width}x{obs.rgb.height} and Nav2 are ready.")
    finally:
        client.close()
        rclpy.shutdown()

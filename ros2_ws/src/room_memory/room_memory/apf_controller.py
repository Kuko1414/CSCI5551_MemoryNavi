"""Own the final velocity topic and autonomous all-around APF escape."""
import json
import math
import time
from dataclasses import fields

import numpy as np
import rclpy
from action_msgs.srv import CancelGoal
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import SetBool, Trigger
from tf2_ros import Buffer, TransformListener, TransformException

from .apf import ApfConfig, MotionGate, clearance


def yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))


class ApfController(Node):
    def __init__(self):
        super().__init__('apf_controller')
        defaults = ApfConfig()
        self.config = ApfConfig(**{f.name: self.declare_parameter(f.name, getattr(defaults, f.name)).value
                                  for f in fields(defaults)})
        self.gate = MotionGate(self.config)
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.pose = None
        self.pending_scan = None
        self.points_odom = None
        self.scan_at = -math.inf
        self.had_fresh = False
        self.sim_episode = None
        self.cancel_pending = False
        self.cancel_client = self.create_client(CancelGoal, '/navigate_to_pose/_action/cancel_goal')
        self.velocity = self.create_publisher(Twist, '/cmd_vel', 1)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.state = self.create_publisher(String, '/safety/state', latched)
        self.create_subscription(Twist, '/cmd_vel_nominal', self.on_command, 10)
        self.create_subscription(LaserScan, '/scan', self.on_scan, qos_profile_sensor_data)
        self.create_subscription(Odometry, '/odom', self.on_odom, 10)
        self.create_subscription(String, '/sim/status', self.on_sim_status, latched)
        self.create_service(SetBool, '/robot/stop', self.stop)
        self.create_service(SetBool, '/set_motion_enabled', self.enable)
        # Internal admission for ROS clients; unlike enable(), this cannot clear an estop.
        self.create_service(Trigger, '/robot/prepare_motion', self.prepare)
        rate = self.declare_parameter('control_frequency', 20.).value
        self.wall_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.create_timer(1/rate, self.tick, clock=self.wall_clock)

    def on_odom(self, msg):
        p = msg.pose.pose
        self.pose = [p.position.x, p.position.y, yaw(p.orientation)]

    def on_sim_status(self, msg):
        status = json.loads(msg.data)
        key = (status['layout'], status['episode'])
        if self.sim_episode is not None and key != self.sim_episode:
            self.gate.stop()
            self.gate.recovering = False
            self.gate.release_count = 0
            self.pending_scan = self.points_odom = None
            self.scan_at = -math.inf
            self.cancel_navigation()
            self.publish_velocity(0., 0.)
        self.sim_episode = key

    def on_command(self, msg):
        self.gate.command(msg.linear.x, msg.angular.z, time.monotonic())

    def on_scan(self, msg):
        self.pending_scan = (msg, time.monotonic())

    def process_scan(self):
        if self.pending_scan is None or self.pose is None:
            return
        msg, arrived = self.pending_scan
        try:
            transform = self.tf.lookup_transform('odom', msg.header.frame_id, Time.from_msg(msg.header.stamp))
        except TransformException:
            return  # The corresponding TF may arrive just after the scan.
        values = np.asarray(msg.ranges, dtype=float)
        valid = np.isfinite(values) & (values >= msg.range_min) & (values <= msg.range_max)
        self.pending_scan = None
        if not np.any(valid | np.isposinf(values)):
            return
        angles = msg.angle_min+np.arange(len(values))*msg.angle_increment
        points = np.column_stack((values[valid]*np.cos(angles[valid]), values[valid]*np.sin(angles[valid])))
        t = transform.transform
        a = yaw(t.rotation)
        rotation = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        self.points_odom = points @ rotation.T + [t.translation.x, t.translation.y]
        self.scan_at = arrived
        if self.gate.observe(clearance(self.current_points(), self.config.robot_radius)):
            self.publish_velocity(0., 0.)
            self.cancel_navigation()

    def current_points(self):
        if self.points_odom is None or self.pose is None:
            return np.empty((0, 2))
        x, y, a = self.pose
        rotation = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        return (self.points_odom-[x, y]) @ rotation

    def fresh(self):
        return self.points_odom is not None and time.monotonic()-self.scan_at < self.config.scan_timeout

    def publish_velocity(self, v, w):
        msg = Twist()
        msg.linear.x, msg.angular.z = float(v), float(w)
        self.velocity.publish(msg)

    def cancel_navigation(self):
        if self.cancel_pending or not self.cancel_client.service_is_ready():
            return
        self.cancel_pending = True
        future = self.cancel_client.call_async(CancelGoal.Request())
        future.add_done_callback(self.cancel_done)

    def cancel_done(self, future):
        self.cancel_pending = False
        try:
            future.result()
        except Exception as exc:
            self.get_logger().error(f'Navigation cancellation failed: {exc}')

    def stop(self, request, response):
        self.gate.stop(request.data)
        self.publish_velocity(0., 0.)
        self.cancel_navigation()
        self.tick()
        response.success = True
        response.message = 'estop_latched' if self.gate.estop else 'nominal_stopped; APF remains active'
        return response

    def enable(self, request, response):
        if request.data:
            self.gate.enable()
            if self.fresh() and clearance(self.current_points(), self.config.robot_radius) < self.config.trigger_clearance:
                if self.gate.observe(clearance(self.current_points(), self.config.robot_radius)):
                    self.cancel_navigation()
            response.message = 'enabled; waiting for a new motion request'
        else:
            self.gate.stop(True)
            self.cancel_navigation()
            response.message = 'estop_latched'
        self.publish_velocity(0., 0.)
        self.tick()
        response.success = True
        return response

    def prepare(self, request, response):
        self.process_scan()
        response.success = not self.cancel_pending and self.gate.prepare(self.fresh())
        response.message = 'ready' if response.success else ('cancelling_navigation' if self.cancel_pending else self.gate.mode)
        self.publish_state()
        return response

    def publish_state(self):
        minimum = self.gate.minimum
        record = dict(mode=self.gate.mode, reason=self.gate.reason,
                      min_clearance_m=minimum if math.isfinite(minimum) else None,
                      motion_allowed=self.gate.allowed(self.fresh()) and not self.cancel_pending,
                      estop=self.gate.estop, recovering=self.gate.recovering,
                      stop_epoch=self.gate.stop_epoch, release_count=self.gate.release_count,
                      nominal_enabled=not self.gate.hold_nominal,
                      robot_radius_m=self.config.robot_radius,
                      scan_age_s=time.monotonic()-self.scan_at if math.isfinite(self.scan_at) else None)
        self.state.publish(String(data=json.dumps(record, allow_nan=False)))

    def tick(self):
        self.process_scan()
        fresh = self.fresh()
        if self.had_fresh and not fresh:
            self.gate.stop()
            self.gate.release_count = 0
            self.cancel_navigation()
        self.had_fresh = fresh
        v, w = self.gate.step(self.current_points(), fresh, time.monotonic())
        self.publish_velocity(v, w)
        self.publish_state()


def main(args=None):
    rclpy.init(args=args)
    node = ApfController()
    try:
        rclpy.spin(node)
    finally:
        node.publish_velocity(0., 0.)
        node.destroy_node()
        rclpy.shutdown()

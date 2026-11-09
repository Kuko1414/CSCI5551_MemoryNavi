"""Convert relative motion requests to Nav2 goals and publish robot state."""
import json
import math
import time

import rclpy
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
from rclpy.action import ActionClient
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from std_msgs.msg import String
from std_srvs.srv import Trigger, SetBool
from tf2_ros import Buffer, TransformListener, TransformException
from room_memory_interfaces.msg import RelativeGoal

from .apf import relative_target
from .apf_controller import yaw


class RelativeMotionController(Node):
    def __init__(self):
        super().__init__('relative_motion_controller')
        self.timeout = self.declare_parameter('navigation_timeout', 120.).value
        self.nav = ActionClient(self, NavigateToPose, '/navigate_to_pose')
        self.prepare = self.create_client(Trigger, '/robot/prepare_motion')
        self.stop_client = self.create_client(SetBool, '/robot/stop')
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.odom = None
        self.safety = dict(motion_allowed=False, mode='starting')
        self.frame = None
        self.generation = 0
        self.busy = False
        self.active_nav = None
        self.command_id = ''
        self.state = 'idle'
        self.reason = ''
        self.goal_pose = None
        self.started = None
        self.last_request = None
        self.feedback = None
        self.finish_status = None
        self.settle_stamp = None
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.publisher = self.create_publisher(String, '/robot/state', latched)
        self.create_subscription(RelativeGoal, '/robot/relative_goal', self.on_goal, 10)
        self.create_subscription(Odometry, '/odom', self.on_odom, 10)
        self.create_subscription(String, '/safety/state', self.on_safety, latched)
        self.create_subscription(String, '/camera/frame_info', self.on_frame, qos_profile_sensor_data)
        self.wall_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.create_timer(.1, self.publish_state, clock=self.wall_clock)

    def on_odom(self, msg):
        self.odom = msg

    def on_frame(self, msg):
        self.frame = json.loads(msg.data)

    def on_safety(self, msg):
        state = json.loads(msg.data)
        stopped = state.get('stop_epoch') != self.safety.get('stop_epoch', state.get('stop_epoch'))
        self.safety = state
        danger = state['mode'] in ('estop', 'repelling', 'blocked', 'stale_scan')
        if self.busy and (danger or (stopped and self.state != 'settling')):
            self.interrupt(state['reason'])

    def interrupt(self, reason):
        self.generation += 1
        self.busy = False
        self.state, self.reason = 'interrupted', reason
        if self.active_nav is not None:
            self.active_nav.cancel_goal_async()
            self.active_nav = None

    def on_goal(self, request):
        reason = None
        if self.busy:
            reason = 'motion_in_progress'
        elif not self.safety.get('motion_allowed'):
            reason = self.safety.get('mode', 'safety_not_ready')
        elif not self.nav.server_is_ready() or not self.prepare.service_is_ready():
            reason = 'navigation_not_ready'
        elif not all(math.isfinite(v) for v in (request.distance_m, request.yaw_deg)):
            reason = 'nonfinite_relative_goal'
        if reason:
            self.last_request = dict(command_id=request.command_id, status='rejected', reason=reason)
            self.publish_state()
            return
        try:
            transform = self.tf.lookup_transform('map', 'base_link', Time()).transform
        except TransformException as exc:
            self.last_request = dict(command_id=request.command_id, status='rejected', reason=str(exc))
            self.publish_state()
            return
        pose = [transform.translation.x, transform.translation.y, yaw(transform.rotation)]
        self.goal_pose = relative_target(pose, request.distance_m, request.yaw_deg)
        self.command_id = request.command_id
        self.state, self.reason, self.busy = 'preparing', '', True
        self.feedback = None
        self.started = time.monotonic()
        self.generation += 1
        generation = self.generation
        self.last_request = dict(command_id=request.command_id, status='accepted')
        future = self.prepare.call_async(Trigger.Request())
        future.add_done_callback(lambda f: self.prepared(f, generation))

    def prepared(self, future, generation):
        if generation != self.generation:
            return
        response = future.result()
        if not response.success:
            self.state, self.reason, self.busy = 'rejected', response.message, False
            return
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        x, y, a = self.goal_pose
        goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
        goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(a/2), math.cos(a/2)
        future = self.nav.send_goal_async(goal, feedback_callback=self.on_feedback)
        future.add_done_callback(lambda f: self.goal_sent(f, generation))

    def goal_sent(self, future, generation):
        handle = future.result()
        if generation != self.generation:
            if handle.accepted:
                handle.cancel_goal_async()
            return
        if not handle.accepted:
            self.state, self.reason, self.busy = 'rejected', 'nav2_rejected', False
            return
        self.active_nav, self.state = handle, 'moving'
        handle.get_result_async().add_done_callback(lambda f: self.finished(f, generation))

    def on_feedback(self, msg):
        self.feedback = dict(distance_remaining=msg.feedback.distance_remaining,
                             number_of_recoveries=msg.feedback.number_of_recoveries)

    def finished(self, future, generation):
        if generation != self.generation:
            return
        status = future.result().status
        self.active_nav = None
        self.finish_status = {4: 'completed', 5: 'interrupted'}.get(status, 'failed')
        self.state = 'settling'
        self.settle_stamp = self.get_clock().now().nanoseconds
        self.reason = f'nav2_status_{status}'
        if self.stop_client.service_is_ready():
            self.stop_client.call_async(SetBool.Request(data=False))

    def publish_state(self):
        if self.state == 'settling' and self.odom:
            stamp = self.odom.header.stamp
            velocity = self.odom.twist.twist
            if (stamp.sec*1000000000+stamp.nanosec > self.settle_stamp
                    and math.hypot(velocity.linear.x, velocity.linear.y) <= .025
                    and abs(velocity.angular.z) <= .08):
                self.state, self.busy = self.finish_status, False
        if self.busy and time.monotonic()-self.started > self.timeout:
            self.interrupt('navigation_timeout')
            if self.stop_client.service_is_ready():
                self.stop_client.call_async(SetBool.Request(data=False))
        record = dict(command_id=self.command_id, status=self.state, reason=self.reason,
                      goal_pose=self.goal_pose, last_request=self.last_request, feedback=self.feedback,
                      motion_allowed=self.safety.get('motion_allowed', False) and not self.busy,
                      safety=self.safety, image_id=self.frame['image_id'] if self.frame else None)
        if self.odom:
            p, v = self.odom.pose.pose, self.odom.twist.twist
            record.update(pose=dict(frame_id=self.odom.header.frame_id,
                                   x=p.position.x, y=p.position.y, yaw=yaw(p.orientation),
                                   stamp=dict(sec=self.odom.header.stamp.sec, nanosec=self.odom.header.stamp.nanosec)),
                          velocity=dict(linear=v.linear.x, angular=v.angular.z))
        self.publisher.publish(String(data=json.dumps(record, allow_nan=False)))


def main(args=None):
    rclpy.init(args=args)
    node = RelativeMotionController()
    try:
        rclpy.spin(node)
    finally:
        if node.active_nav is not None:
            node.active_nav.cancel_goal_async()
        node.destroy_node()
        rclpy.shutdown()

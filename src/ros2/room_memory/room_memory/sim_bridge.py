"""Connect Webots to the Nav2 clock, localization, laser and camera services."""

import json
import math
import time
import uuid
from pathlib import Path

import numpy as np
import rclpy
from builtin_interfaces.msg import Time
from controller import Supervisor
from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from room_memory_interfaces.srv import Observation
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, LaserScan
from std_srvs.srv import SetBool
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

from spatial_memory.frames import default_store, frame_metadata


def transform(parent, child, stamp, xyz, rotation):
    msg = TransformStamped()
    msg.header.frame_id = parent
    msg.header.stamp = stamp
    msg.child_frame_id = child
    t, q = msg.transform.translation, msg.transform.rotation
    t.x, t.y, t.z = map(float, xyz)
    q.x, q.y, q.z, q.w = map(float, rotation)
    return msg


def image(array, encoding, header):
    height, width = array.shape[:2]
    return Image(
        header=header,
        height=height,
        width=width,
        encoding=encoding,
        step=array.strides[0],
        data=array.tobytes(),
    )


class SimBridge(Node):
    def __init__(self, robot):
        super().__init__("sim_bridge")
        self.robot = robot
        self.body = robot.getSelf()
        self.timestep = int(robot.getBasicTimeStep())
        self.body.enablePoseTracking(self.timestep)
        self.tick = 0
        self.session = uuid.uuid4().hex
        geometry = Path("/project/assets/maps/complete_apartment.public_geometry.json")
        self.world_hash = json.loads(geometry.read_text())["world_sha256"]
        default_store().set_active("complete_apartment", self.world_hash, self.session, 1)
        self.latest = Observation.Response()
        self.enabled = False
        self.command = Twist()
        self.last_command = 0.0
        self.motors = [robot.getDevice("wheel_" + side) for side in ("fl", "fr", "bl", "br")]
        for motor in self.motors:
            motor.setPosition(float("inf"))
            motor.setVelocity(0.0)
        self.lidar = robot.getDevice("lidar")
        self.camera = robot.getDevice("rgb")
        self.depth = robot.getDevice("depth")
        self.lidar.enable(self.timestep * 3)
        self.camera.enable(self.timestep * 5)
        self.depth.enable(self.timestep * 5)
        self.clock = self.create_publisher(Clock, "/clock", 10)
        self.odom = self.create_publisher(Odometry, "/odom", 10)
        self.scan = self.create_publisher(LaserScan, "/scan", qos_profile_sensor_data)
        self.tf = TransformBroadcaster(self)
        self.static = StaticTransformBroadcaster(self)
        self.static.sendTransform(
            [
                transform("map", "odom", Time(), [0, 0, 0], [0, 0, 0, 1]),
                transform("base_link", "lidar_link", Time(), [0, 0, 0.15], [0, 0, 0, 1]),
                transform(
                    "base_link", "camera_optical_frame", Time(), [0.12, 0, 0.5], [-0.5, 0.5, -0.5, 0.5]
                ),
            ]
        )
        self.create_subscription(Twist, "/cmd_vel", self.on_velocity, 10)
        self.create_service(SetBool, "/set_motion_enabled", self.set_motion)
        self.create_service(Observation, "/observe", self.observe)

    def observe(self, request, response):
        return self.latest

    def on_velocity(self, command):
        self.command = command
        self.last_command = time.monotonic()

    def set_motion(self, request, response):
        self.enabled = request.data
        self.command = Twist()
        self.drive()
        response.success = True
        return response

    def drive(self):
        x = yaw_rate = 0.0
        if self.enabled and time.monotonic() - self.last_command < 0.5:
            x = self.command.linear.x
            yaw_rate = self.command.angular.z
        # Differential drive, 60 mm radius and 108 mm half-track.
        turn = 0.108057 * yaw_rate
        for motor, speed in zip(self.motors, (x - turn, x + turn, x - turn, x + turn)):
            motor.setVelocity(speed / 0.06)

    def publish_scan(self, stamp):
        # Reverse clockwise Webots samples and filter isolated depth-edge spikes.
        rays = np.asarray(self.lidar.getRangeImage(), dtype=float)[::-1]
        rays = np.where((rays >= 0.05) & np.isfinite(rays), rays, np.inf)
        scan = LaserScan()
        scan.header.stamp = stamp
        scan.header.frame_id = "lidar_link"
        scan.angle_min, scan.angle_max = -math.pi, math.pi
        scan.angle_increment = 2 * math.pi / (len(rays) - 1)
        scan.range_min, scan.range_max = 0.05, 12.0
        scan.scan_time = self.timestep * 3 / 1000
        scan.ranges = np.median([np.roll(rays, 1), rays, np.roll(rays, -1)], axis=0).tolist()
        self.scan.publish(scan)

    def capture(self, pose, velocity):
        pixels = self.camera.getImage()
        if not pixels:
            return
        w, h = self.camera.getWidth(), self.camera.getHeight()
        rgb = np.frombuffer(pixels, np.uint8).reshape(h, w, 4)[:, :, 2::-1].copy()
        depth = (
            np.ctypeslib.as_array(self.depth.getRangeImage("buffer"), shape=(h * w,))
            .reshape(h, w)
            .astype("<f4")
        )
        info = CameraInfo(width=w, height=h, distortion_model="plumb_bob")
        info.header.stamp = pose.header.stamp
        info.header.frame_id = "camera_optical_frame"
        f = w / (2 * math.tan(self.camera.getFov() / 2))
        info.k = [f, 0.0, w / 2, 0.0, f, h / 2, 0.0, 0.0, 1.0]
        info.p = [f, 0.0, w / 2, 0.0, 0.0, f, h / 2, 0.0, 0.0, 0.0, 1.0, 0.0]
        info.d = [0.0] * 5
        oid = self.tick // 5
        meta = frame_metadata("complete_apartment", self.world_hash, self.session, 1, oid, pose, info)
        self.latest = Observation.Response(
            ready=True,
            episode=1,
            observation_id=oid,
            pose=pose,
            velocity=velocity,
            rgb=image(rgb, "rgb8", info.header),
            depth=image(depth, "32FC1", info.header),
            camera_info=info,
            metadata=json.dumps(meta),
        )

    def step(self):
        self.tick += 1
        now = self.robot.getTime()
        stamp = Time(sec=int(now), nanosec=int((now - int(now)) * 1e9))
        self.clock.publish(Clock(clock=stamp))
        matrix = self.body.getPose()
        xyz = [matrix[3], matrix[7], matrix[11]]
        yaw = math.atan2(matrix[4], matrix[0])
        rotation = [0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2)]
        self.tf.sendTransform(transform("odom", "base_link", stamp, xyz, rotation))
        pose = PoseStamped()
        pose.header.frame_id = "map"
        pose.header.stamp = stamp
        p, q = pose.pose.position, pose.pose.orientation
        p.x, p.y, p.z = xyz
        q.x, q.y, q.z, q.w = rotation
        odom = Odometry(child_frame_id="base_link")
        odom.header.stamp, odom.header.frame_id = stamp, "odom"
        odom.pose.pose = pose.pose
        vx, vy, _, _, _, omega = self.body.getVelocity()
        velocity = odom.twist.twist
        velocity.linear.x = math.cos(yaw) * vx + math.sin(yaw) * vy
        velocity.linear.y = -math.sin(yaw) * vx + math.cos(yaw) * vy
        velocity.angular.z = omega
        self.odom.publish(odom)
        self.drive()
        if self.tick % 3 == 0:
            self.publish_scan(stamp)
        if self.tick % 5 == 0:
            self.capture(pose, velocity)


def main():
    robot = Supervisor()
    rclpy.init()
    bridge = SimBridge(robot)
    try:
        while rclpy.ok() and robot.step(bridge.timestep) != -1:
            rclpy.spin_once(bridge, timeout_sec=0.0)
            bridge.step()
    finally:
        for motor in bridge.motors:
            motor.setVelocity(0.0)
        bridge.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

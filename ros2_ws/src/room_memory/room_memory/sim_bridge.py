"""Single Webots controller publishing synchronized ROS sensors and truth pose.

The observation service exposes RGB/depth/robot pose only. Instance masks and
contact truth are published exclusively on the evaluator topic; agent code must
never subscribe to that topic. Motion watchdog uses monotonic wall time.
"""
from __future__ import annotations

import json
import math
import os
import time
import uuid
from pathlib import Path

import numpy as np
import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, LaserScan
from std_msgs.msg import String
from std_srvs.srv import SetBool
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster
from room_memory_interfaces.srv import Observation, ResetEpisode, LoadWorld
from .geometry import filter_scan
from spatial_memory.frames import frame_metadata, default_store


def stamp(seconds):
    sec=int(seconds)
    return Time(sec=sec,nanosec=int((seconds-sec)*1e9))


class SimBridge(Node):
    """Own the simulator step, ensuring all observations share a single frame."""

    def __init__(self, robot):
        super().__init__('sim_bridge')
        self.robot=robot; self.body=robot.getSelf()
        self.root=Path(self.declare_parameter('project_root','/project').value)
        self.layout=self.declare_parameter('layout','layout_a').value
        self.scene=json.loads((self.root/'assets/scenes'/f'{self.layout}.json').read_text())
        self.capture_session_id=uuid.uuid4().hex
        self.frame_store=default_store()
        self.latest_frame_metadata=None
        for obj in self.scene['objects']:
            node=robot.getFromDef(obj['id'])
            if node is None or math.dist(node.getPosition(),obj['position'])>1e-5:
                raise RuntimeError('world_scene_mismatch:'+obj['id'])
        self.next_world=None
        self.timestep=int(robot.getBasicTimeStep()); self.tick=0
        self.body.enablePoseTracking(self.timestep)
        self.body.enableContactPointsTracking(self.timestep, True)
        self.episode=1;self.observation_id=0;self.latest=None;self.after_reset=0
        self.contact_count=0;self.was_contact=False;self.path_length=0.;self.prev=None
        self.last_command=time.monotonic();self.target=Twist()
        self.motion_enabled=False
        self.ranges=[float('inf')]*360
        self.raw_ranges=list(self.ranges)
        self.motors=[robot.getDevice('wheel_'+n) for n in ['fl','fr','bl','br']]
        for m in self.motors: m.setPosition(float('inf'));m.setVelocity(0.)
        self.lidar=robot.getDevice('lidar');self.camera=robot.getDevice('rgb');self.depth=robot.getDevice('depth')
        self.lidar.enable(self.timestep*3)
        self.camera.enable(self.timestep*5);self.depth.enable(self.timestep*5)
        self.camera.recognitionEnable(self.timestep*5)
        self.camera.enableRecognitionSegmentation()
        sensor_qos=QoSProfile(depth=5,reliability=ReliabilityPolicy.BEST_EFFORT)
        self.pub_clock=self.create_publisher(Clock,'/clock',10)
        self.pub_odom=self.create_publisher(Odometry,'/odom',10)
        self.pub_scan=self.create_publisher(LaserScan,'/scan',sensor_qos)
        self.pub_scan_raw=self.create_publisher(LaserScan,'/scan_raw',sensor_qos)
        self.pub_rgb=self.create_publisher(Image,'/camera/image_raw',sensor_qos)
        self.pub_depth=self.create_publisher(Image,'/camera/depth',sensor_qos)
        self.pub_info=self.create_publisher(CameraInfo,'/camera/camera_info',sensor_qos)
        self.pub_frame_info=self.create_publisher(String,'/camera/frame_info',QoSProfile(depth=32,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.pub_eval=self.create_publisher(String,'/evaluation/telemetry',10)
        self.pub_state=self.create_publisher(String,'/sim/status',QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.tf=TransformBroadcaster(self);self.static=StaticTransformBroadcaster(self)
        self.create_subscription(Twist,'/cmd_vel',self.on_velocity,10)
        self.create_service(Observation,'/observe',self.observe)
        self.create_service(ResetEpisode,'/reset_episode',self.reset)
        self.create_service(SetBool,'/set_motion_enabled',self.set_motion)
        self.create_service(LoadWorld,'/load_world',self.load_world)
        self.static.sendTransform([self.transform('map','odom',[0,0,0],[0,0,0,1]),
                                  self.transform('base_link','lidar_link',[0,0,.15],[0,0,0,1]),
                                  self.transform('base_link','camera_optical_frame',[.12,0,.5],[-.5,.5,-.5,.5])])
        self.publish_status()
        self.get_logger().info(f'Webots connected: {self.layout}, domain={os.getenv("ROS_DOMAIN_ID")}')

    def transform(self,parent,child,xyz,quat):
        t=TransformStamped();t.header.frame_id=parent;t.child_frame_id=child
        t.header.stamp=stamp(self.robot.getTime())
        t.transform.translation.x,t.transform.translation.y,t.transform.translation.z=map(float,xyz)
        t.transform.rotation.x,t.transform.rotation.y,t.transform.rotation.z,t.transform.rotation.w=map(float,quat)
        return t

    def publish_status(self):
        self.frame_store.set_active(self.layout,self.scene['world_sha256'],self.capture_session_id,self.episode)
        self.pub_state.publish(String(data=json.dumps(dict(layout=self.layout,episode=self.episode,
            capture_session_id=self.capture_session_id,world_sha256=self.scene['world_sha256']))))

    def on_velocity(self,msg):
        if not all(math.isfinite(v) for v in [msg.linear.x,msg.linear.y,msg.angular.z]): return
        self.target=msg;self.last_command=time.monotonic()

    def set_motion(self,req,res):
        self.motion_enabled=req.data
        self.target=Twist()
        if not req.data:
            for motor in self.motors:motor.setVelocity(0.)
        res.success=True;res.message='enabled' if req.data else 'stopped';return res

    def load_world(self,req,res):
        host_root=os.getenv('ROOM_MEMORY_HOST_ROOT')
        if req.layout not in ('layout_a','layout_b','complete_apartment') or not host_root:
            res.message='unknown_layout_or_host_root';return res
        self.motion_enabled=False;self.target=Twist()
        for motor in self.motors:motor.setVelocity(0.)
        self.next_world=str(Path(host_root)/'assets/worlds'/f'{req.layout}.wbt')
        res.accepted=True;res.message='loading';return res

    def reset(self,request,response):
        if not all(math.isfinite(v) for v in [request.x,request.y,request.yaw]):
            response.message='nonfinite_pose';return response
        self.target=Twist()
        self.motion_enabled=False
        for m in self.motors:m.setVelocity(0.)
        self.body.getField('translation').setSFVec3f([request.x,request.y,.10])
        self.body.getField('rotation').setSFRotation([0.,0.,1.,request.yaw])
        self.body.resetPhysics();self.episode+=1;self.latest=None;self.after_reset=0
        self.contact_count=0;self.was_contact=False;self.path_length=0.;self.prev=None
        self.publish_status();response.success=True;response.episode=self.episode;response.message='reset'
        return response

    def observe(self,request,response):
        response.episode=self.episode
        if self.latest is None or self.after_reset<10:return response
        pose,rgb,depth,info,oid,velocity=self.latest
        response.ready=True;response.observation_id=oid
        response.pose=pose;response.rgb=rgb;response.depth=depth;response.camera_info=info
        response.velocity=velocity
        return response

    def image(self,array,encoding,frame):
        msg=Image();msg.header.stamp=stamp(self.robot.getTime());msg.header.frame_id=frame
        msg.height,msg.width=array.shape[:2];msg.encoding=encoding;msg.is_bigendian=0
        msg.step=array.strides[0];msg.data=array.tobytes();return msg

    def step(self):
        self.tick+=1;self.after_reset+=1;now=self.robot.getTime()
        self.pub_clock.publish(Clock(clock=stamp(now)))
        matrix=self.body.getPose()
        xyz=[matrix[3],matrix[7],matrix[11]]
        yaw=math.atan2(matrix[4],matrix[0]);q=[0.,0.,math.sin(yaw/2),math.cos(yaw/2)]
        vel=self.body.getVelocity();vx=math.cos(yaw)*vel[0]+math.sin(yaw)*vel[1]
        if self.after_reset>=3:
            if self.prev is not None:self.path_length+=math.hypot(xyz[0]-self.prev[0],xyz[1]-self.prev[1])
            self.prev=xyz
        pose=PoseStamped();pose.header.frame_id='map';pose.header.stamp=stamp(now)
        pose.pose.position.x,pose.pose.position.y,pose.pose.position.z=xyz
        pose.pose.orientation.z=q[2];pose.pose.orientation.w=q[3]
        odom=Odometry();odom.header.stamp=pose.header.stamp;odom.header.frame_id='odom';odom.child_frame_id='base_link';odom.pose.pose=pose.pose
        odom.twist.twist.linear.x=vx;odom.twist.twist.angular.z=vel[5]
        odom.twist.twist.linear.y=-math.sin(yaw)*vel[0]+math.cos(yaw)*vel[1]
        self.pub_odom.publish(odom);self.tf.sendTransform(self.transform('odom','base_link',xyz,q))
        if self.tick%3==0:
            self.raw_ranges=self.lidar.getRangeImage();self.ranges=filter_scan(self.raw_ranges)
        ranges=self.ranges
        if self.tick%3==0:
            scan=LaserScan();scan.header.stamp=stamp(now);scan.header.frame_id='lidar_link'
            scan.angle_min=-math.pi;scan.angle_max=math.pi;scan.angle_increment=2*math.pi/(len(ranges)-1)
            scan.range_min=.05;scan.range_max=12.;scan.scan_time=self.timestep*3/1000
            # Webots rays are ordered left-to-right; ROS angles increase CCW.
            scan.ranges=list(reversed(self.raw_ranges));self.pub_scan_raw.publish(scan)
            scan.ranges=list(reversed(ranges));self.pub_scan.publish(scan)
        closest=min((r for r in ranges if math.isfinite(r) and r>.05),default=12.)
        fresh=self.motion_enabled and time.monotonic()-self.last_command<.5 and self.after_reset>=10
        x=max(-.25,min(.30,self.target.linear.x)) if fresh else 0.
        w=max(-.8,min(.8,self.target.angular.z)) if fresh else 0.
        # Axial wheel slip models omni support; differential turning uses half-track.
        lever=.108057
        speeds=[(x-lever*w)/.06,(x+lever*w)/.06,(x-lever*w)/.06,(x+lever*w)/.06]
        for motor,speed in zip(self.motors,speeds):motor.setVelocity(float(speed))
        contact=self.after_reset>=3 and any(c.point[2]>.025 for c in self.body.getContactPoints(True))
        if contact and not self.was_contact:self.contact_count+=1
        self.was_contact=contact
        if self.tick%5:return
        rgbbuf=self.camera.getImage()
        if not rgbbuf:return
        width,height=self.camera.getWidth(),self.camera.getHeight()
        rgb=np.frombuffer(rgbbuf,dtype=np.uint8).reshape(height,width,4)[:,:,:3][:,:,::-1].copy()
        dep=np.ctypeslib.as_array(self.depth.getRangeImage('buffer'),shape=(height*width,)).reshape(height,width).copy().astype('<f4')
        rgbmsg=self.image(rgb,'rgb8','camera_optical_frame');depmsg=self.image(dep,'32FC1','camera_optical_frame')
        info=CameraInfo();info.header=rgbmsg.header;info.width=width;info.height=height
        f=width/(2*math.tan(self.camera.getFov()/2));info.k=[f,0.,width/2,0.,f,height/2,0.,0.,1.]
        info.p=[f,0.,width/2,0.,0.,f,height/2,0.,0.,0.,1.,0.];info.distortion_model='plumb_bob';info.d=[0.]*5
        self.observation_id+=1;self.latest=(pose,rgbmsg,depmsg,info,self.observation_id,odom.twist.twist)
        self.latest_frame_metadata=frame_metadata(self.layout,self.scene['world_sha256'],self.capture_session_id,
                                                 self.episode,self.observation_id,pose,info)
        self.pub_frame_info.publish(String(data=json.dumps(self.latest_frame_metadata,allow_nan=False)))
        self.pub_rgb.publish(rgbmsg);self.pub_depth.publish(depmsg);self.pub_info.publish(info)
        visible={}
        segbuf=self.camera.getRecognitionSegmentationImage()
        if segbuf:
            seg=np.frombuffer(segbuf,dtype=np.uint8).reshape(height,width,4)[:,:,:3]
            for o in self.scene['objects']:
                visible[o['id']]=int(np.count_nonzero(np.all(seg==o['recognition_rgb'][::-1],axis=2)))
        telemetry=dict(episode=self.episode,observation_id=self.observation_id,sim_time=now,
                       pose=[xyz[0],xyz[1],yaw],speed=math.hypot(vel[0],vel[1]),
                       angular_speed=vel[5],path_length_m=self.path_length,contact_count=self.contact_count,
                       contact=contact,visible_pixels=visible,scan_min=closest,
                       scan_min_raw=min((r for r in self.raw_ranges if math.isfinite(r) and r>.05),default=12.),
                       scan_filter='circular_median_3')
        self.pub_eval.publish(String(data=json.dumps(telemetry)))


def main(args=None):
    os.environ.setdefault('WEBOTS_HOME','/opt/ros/humble')
    from controller import Supervisor
    robot=Supervisor();rclpy.init(args=args);node=SimBridge(robot)
    try:
        while rclpy.ok() and robot.step(node.timestep)!=-1:
            rclpy.spin_once(node,timeout_sec=0.)
            if node.next_world:
                time.sleep(.1)
                robot.worldLoad(node.next_world)
                robot.step(node.timestep)  # Flush the queued Supervisor command before cleanup.
                break
            node.step()
    finally:
        if not node.next_world:
            for motor in node.motors:motor.setVelocity(0.)
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

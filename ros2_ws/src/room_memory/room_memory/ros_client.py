"""Blocking task-facing adapters; ROS callbacks run on a dedicated executor."""
from __future__ import annotations
import json,math,threading,time
import rclpy
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from nav2_msgs.action import NavigateToPose
from nav2_msgs.srv import ClearEntireCostmap
from lifecycle_msgs.srv import GetState
from std_srvs.srv import SetBool,Trigger
from std_msgs.msg import String
from rclpy.qos import QoSProfile,DurabilityPolicy
from geometry_msgs.msg import Twist
from room_memory_interfaces.srv import Observation,ResetEpisode,QueryMemory


class OperationCancelled(RuntimeError):pass


def pose_xyyaw(pose):
    p=pose.pose if hasattr(pose,'pose') else pose;q=p.orientation
    return [p.position.x,p.position.y,math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))]


class RosClient(Node):
    def __init__(self,name='navigation_client'):
        super().__init__(name,parameter_overrides=[Parameter('use_sim_time',value=True)])
        self.obs=self.create_client(Observation,'/observe');self.reset_srv=self.create_client(ResetEpisode,'/reset_episode')
        self.memory=self.create_client(QueryMemory,'/query_memory');self.motion=self.create_client(SetBool,'/set_motion_enabled')
        self.stop_srv=self.create_client(SetBool,'/robot/stop')
        self.prepare_srv=self.create_client(Trigger,'/robot/prepare_motion')
        self.safety={}
        self.create_subscription(String,'/safety/state',self.on_safety,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.nav=ActionClient(self,NavigateToPose,'/navigate_to_pose');self.active_nav=None
        self.nav_state=self.create_client(GetState,'/bt_navigator/get_state')
        self.zero=self.create_publisher(Twist,'/cmd_vel_nominal',10)
        self._runner_executor=MultiThreadedExecutor(num_threads=2);self._runner_executor.add_node(self)
        self.thread=threading.Thread(target=self._runner_executor.spin,daemon=True);self.thread.start()

    def wait(self,future,timeout,cancelled=lambda:False):
        deadline=time.monotonic()+timeout
        while not future.done():
            if cancelled():raise OperationCancelled('cancelled')
            if time.monotonic()>deadline:raise TimeoutError('ros_operation_timeout')
            time.sleep(.02)
        return future.result()

    def service(self,client,req,timeout=10.,cancelled=lambda:False):
        if not client.wait_for_service(timeout_sec=timeout):raise TimeoutError('service_unavailable:'+client.srv_name)
        return self.wait(client.call_async(req),timeout,cancelled)

    def set_motion(self,enabled):
        req=SetBool.Request();req.data=enabled
        result=self.service(self.motion,req,3.)
        if not result.success:raise RuntimeError('motion_gate_failed')

    def on_safety(self,msg):self.safety=json.loads(msg.data)

    def stop(self,emergency=False):
        self.zero.publish(Twist())
        self.service(self.stop_srv,SetBool.Request(data=emergency),3.)
        if self.active_nav is not None:
            handle=self.active_nav;self.active_nav=None
            self.wait(handle.cancel_goal_async(),3.)

    def observe(self,cancelled=lambda:False):
        deadline=time.monotonic()+10.
        while time.monotonic()<deadline:
            o=self.service(self.obs,Observation.Request(),5.,cancelled)
            if o.ready:return o
            time.sleep(.1)
        raise TimeoutError('sensors_not_ready')

    def await_stationary(self,after_ns,timeout=5.):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            obs=self.observe();stamp=obs.pose.header.stamp
            if stamp.sec*1000000000+stamp.nanosec>after_ns and math.hypot(obs.velocity.linear.x,obs.velocity.linear.y)<=.025 and abs(obs.velocity.angular.z)<=.08:return obs
            time.sleep(.05)
        raise TimeoutError('fresh_stationary_observation_unavailable')

    def reset(self,pose):
        self.stop()
        req=ResetEpisode.Request();req.x,req.y,req.yaw=map(float,pose)
        result=self.service(self.reset_srv,req)
        if not result.success:raise ValueError(result.message)
        o=self.observe()
        if o.episode!=result.episode:raise RuntimeError('stale_episode_after_reset')
        for service in ['/local_costmap/clear_entirely_local_costmap','/global_costmap/clear_entirely_global_costmap']:
            client=self.create_client(ClearEntireCostmap,service)
            if client.wait_for_service(timeout_sec=2.):self.wait(client.call_async(ClearEntireCostmap.Request()),3.)
            self.destroy_client(client)
        return result.episode

    def navigate(self,pose,timeout=120.,cancelled=lambda:False):
        if cancelled():raise OperationCancelled('cancelled')
        ready_deadline=time.monotonic()+20.
        while time.monotonic()<ready_deadline:
            state=self.service(self.nav_state,GetState.Request(),5.,cancelled)
            if state.current_state.id==3:break
            time.sleep(.2)
        else:raise TimeoutError('nav2_not_active')
        if not self.nav.wait_for_server(timeout_sec=20.):raise TimeoutError('nav2_unavailable')
        goal=NavigateToPose.Goal();goal.pose.header.frame_id='map';goal.pose.header.stamp=self.get_clock().now().to_msg()
        goal.pose.pose.position.x=float(pose[0]);goal.pose.pose.position.y=float(pose[1]);goal.pose.pose.orientation.z=math.sin(pose[2]/2);goal.pose.pose.orientation.w=math.cos(pose[2]/2)
        admission=self.service(self.prepare_srv,Trigger.Request(),5.,cancelled)
        if not admission.success:raise RuntimeError('motion_unavailable:'+admission.message)
        try:
            handle=self.wait(self.nav.send_goal_async(goal),5.,cancelled)
            if not handle.accepted:raise RuntimeError('nav_goal_rejected')
            self.active_nav=handle;result=self.wait(handle.get_result_async(),timeout,cancelled)
            self.active_nav=None
            return dict(status=result.status,arrived=result.status==4)
        finally:
            self.stop()
            if not self.safety.get('recovering',False):
                self.await_stationary(self.get_clock().now().nanoseconds)

    def close(self):
        self._runner_executor.shutdown(timeout_sec=3.);self.thread.join(timeout=3.);self.destroy_node()

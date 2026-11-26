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
from std_srvs.srv import SetBool
from geometry_msgs.msg import Twist
from std_msgs.msg import String
from rclpy.qos import QoSProfile,DurabilityPolicy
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
        self.nav=ActionClient(self,NavigateToPose,'/navigate_to_pose');self.active_nav=None
        self.nav_state=self.create_client(GetState,'/bt_navigator/get_state')
        self.zero=self.create_publisher(Twist,'/cmd_vel',10)
        self.sim_status={};self.frame_metadata_cache={}
        self.create_subscription(String,'/sim/status',self._sim_status,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.create_subscription(String,'/camera/frame_info',self._frame_info,QoSProfile(depth=32,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self._runner_executor=MultiThreadedExecutor(num_threads=2);self._runner_executor.add_node(self)
        self.thread=threading.Thread(target=self._runner_executor.spin,daemon=True);self.thread.start()

    def wait(self,future,timeout,cancelled=lambda:False,simulation_time=False):
        clock=(lambda:self.get_clock().now().nanoseconds/1e9) if simulation_time else time.monotonic
        deadline=clock()+timeout
        while not future.done():
            if cancelled():raise OperationCancelled('cancelled')
            if clock()>deadline:raise TimeoutError('ros_operation_timeout')
            time.sleep(.02)
        return future.result()

    def _sim_status(self,msg):
        self.sim_status=json.loads(msg.data)

    def _frame_info(self,msg):
        meta=json.loads(msg.data)
        self.frame_metadata_cache[(meta['capture_session_id'],meta['episode'],meta['observation_id'])]=meta
        while len(self.frame_metadata_cache)>64:self.frame_metadata_cache.pop(next(iter(self.frame_metadata_cache)))

    def observation_metadata(self,obs,timeout=3.):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            session=self.sim_status.get('capture_session_id')
            meta=self.frame_metadata_cache.get((session,obs.episode,obs.observation_id))
            if meta is not None:
                stamps=[m.header.stamp for m in (obs.rgb,obs.depth,obs.camera_info,obs.pose)]
                if not all((s.sec,s.nanosec)==(meta['stamp']['sec'],meta['stamp']['nanosec']) for s in stamps):
                    raise ValueError('observation_stamp_mismatch')
                if self.sim_status.get('episode')!=obs.episode:raise ValueError('stale_observation_episode')
                return meta
            time.sleep(.01)
        raise TimeoutError('matching_frame_metadata_unavailable')

    def service(self,client,req,timeout=10.,cancelled=lambda:False):
        if not client.wait_for_service(timeout_sec=timeout):raise TimeoutError('service_unavailable:'+client.srv_name)
        return self.wait(client.call_async(req),timeout,cancelled)

    def set_motion(self,enabled):
        req=SetBool.Request();req.data=enabled
        result=self.service(self.motion,req,3.)
        if not result.success:raise RuntimeError('motion_gate_failed')

    def stop(self):
        self.zero.publish(Twist())
        self.set_motion(False)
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

    def navigate(self,pose,timeout=120.,cancelled=lambda:False,behavior_tree='',simulation_time=False,
                 stop_at=None):
        if cancelled():raise OperationCancelled('cancelled')
        ready_deadline=time.monotonic()+20.
        while time.monotonic()<ready_deadline:
            state=self.service(self.nav_state,GetState.Request(),5.,cancelled)
            if state.current_state.id==3:break
            time.sleep(.2)
        else:raise TimeoutError('nav2_not_active')
        if not self.nav.wait_for_server(timeout_sec=20.):raise TimeoutError('nav2_unavailable')
        goal=NavigateToPose.Goal();goal.pose.header.frame_id='map';goal.pose.header.stamp=self.get_clock().now().to_msg()
        goal.behavior_tree=behavior_tree
        goal.pose.pose.position.x=float(pose[0]);goal.pose.pose.position.y=float(pose[1]);goal.pose.pose.orientation.z=math.sin(pose[2]/2);goal.pose.pose.orientation.w=math.cos(pose[2]/2)
        current_pose = None
        stopped_at_view = False

        def feedback(message):
            nonlocal current_pose
            current_pose = message.feedback.current_pose

        def stop_requested():
            nonlocal stopped_at_view
            if cancelled():
                return True
            if stop_at is not None and current_pose is not None and current_pose.header.frame_id == 'map':
                stopped_at_view = stop_at(pose_xyyaw(current_pose))
            return stopped_at_view

        self.set_motion(True)
        try:
            handle=self.wait(self.nav.send_goal_async(goal, feedback_callback=feedback if stop_at else None),5.,cancelled)
            if not handle.accepted:raise RuntimeError('nav_goal_rejected')
            self.active_nav=handle;result=self.wait(handle.get_result_async(),timeout,stop_requested,simulation_time)
            self.active_nav=None
            return dict(status=result.status,arrived=result.status==4)
        except OperationCancelled:
            if not stopped_at_view:
                raise
            return dict(status='observation_pose_reached', arrived=False, reason='stopped_for_target_observation')
        finally:
            self.stop()
            self.await_stationary(self.get_clock().now().nanoseconds)

    def close(self):
        self._runner_executor.shutdown(timeout_sec=3.);self.thread.join(timeout=3.);self.destroy_node()

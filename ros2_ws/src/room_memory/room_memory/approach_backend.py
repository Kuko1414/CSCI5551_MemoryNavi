"""ROS implementation of the shared geometry contract; no semantic target lookup."""
import importlib.util,json,math,time
from contextlib import contextmanager
from pathlib import Path
import numpy as np
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import ComputePathToPose
from rclpy.action import ActionClient
from action_msgs.srv import CancelGoal
from .ros_client import RosClient,pose_xyyaw
from spatial_memory.approach import plan_approach,crosses_portal,angle_difference,boundary_distance
from spatial_memory.frames import default_store,project_frame
from spatial_memory.execution_timing import execution_phase


class RosGeometry:
    def __init__(self,geometry_path,project_root='/project'):
        self.geometry=json.loads(Path(geometry_path).read_text());self.root=Path(project_root)
        self.client=RosClient('research_geometry');self.store=default_store()

    def observation(self,save=False):
        obs=self.client.observe();meta=self.client.observation_metadata(obs)
        if meta['world_sha256']!=self.geometry['world_sha256']:raise ValueError('world_version_mismatch')
        if save:
            rgb=np.frombuffer(obs.rgb.data,np.uint8).reshape(obs.rgb.height,obs.rgb.width,3)
            depth=np.frombuffer(obs.depth.data,'<f4').reshape(obs.depth.height,obs.depth.width)
            meta=self.store.put(rgb,depth,meta)
        return obs,meta

    def compute_path(self,start,goal,timeout_s=10.):
        action=ActionClient(self.client,ComputePathToPose,'/compute_path_to_pose');handle=None
        try:
            if not action.wait_for_server(timeout_sec=min(3.,timeout_s)):return {'status':'unavailable','reason':'planner_unavailable'}
            request=ComputePathToPose.Goal();request.planner_id='GridBased';request.use_start=True
            for name,p in [('start',start),('goal',goal)]:
                msg=PoseStamped();msg.header.frame_id='map';msg.header.stamp=self.client.get_clock().now().to_msg()
                msg.pose.position.x=float(p[0]);msg.pose.position.y=float(p[1]);msg.pose.orientation.z=math.sin(p[2]/2);msg.pose.orientation.w=math.cos(p[2]/2)
                setattr(request,name,msg)
            handle=self.client.wait(action.send_goal_async(request),min(5.,timeout_s))
            if not handle.accepted:return {'status':'rejected','reason':'planner_goal_rejected'}
            response=self.client.wait(handle.get_result_async(),min(10.,timeout_s))
            if response.status!=4:return {'status':'failed','reason':'nav2_status_'+str(response.status)}
            path=[[p.pose.position.x,p.pose.position.y,pose_xyyaw(p)[2]] for p in response.result.path.poses]
            return {'status':'succeeded','path':path}
        except TimeoutError:
            if handle is not None:self.client.wait(handle.cancel_goal_async(),2.)
            return {'status':'timeout','reason':'planner_timeout'}
        finally:action.destroy()

    def plan(self,target,start=None,timeout_s=30.,max_plan_attempts=8):
        obs,meta=self.observation();current=pose_xyyaw(obs.pose)
        if start is None:start=current
        if target.get('image_id'):
            image_id=self.store.resolve(image_id=target['image_id'],current_only=True)
            grounded=project_frame(self.store,image_id,target['bbox'])
            target={'surface_point':grounded['surface_point'],'source_ref':{'image_id':image_id,'bbox':target['bbox']}}
        spec=importlib.util.spec_from_file_location('_native_motion_geometry',self.root/'agent/tools/motion_geometry.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        checks=module.read_motion_geometry(self.client,current)
        camera={'k':meta['camera_info']['k'],'width':meta['width'],'height':meta['height'],
                'base_z':meta['robot_pose']['position'][2]}
        free=lambda p:0<=checks.collision_cost(p,0.)<254 and checks.clearance_at(p)>0.
        result=plan_approach(target,start,self.geometry,camera,self.compute_path,free,
            timeout_s=timeout_s,max_plan_attempts=max_plan_attempts,backend='nav2')
        result['current_pose']=current;result['observation_image_id']=meta['image_id']
        result['footprint_check']='native_global_and_available_local_costmap';return result

    def execute(self,goal,wall_timeout_s=180.,observation_target=None):
        if len(goal)!=3 or not all(math.isfinite(float(v)) for v in goal):raise ValueError('goal_requires_x_y_yaw')
        start=time.monotonic();initial=self.client.observe();before=pose_xyyaw(initial.pose)
        stop_at = None
        if observation_target is not None:
            bounds = observation_target['aabb']
            distance = observation_target['within_distance_m']
            center = np.mean(bounds, axis=0)
            # Keep the target near the middle of the camera's horizontal view.
            facing_tolerance = math.atan2(initial.camera_info.width / 4, initial.camera_info.k[0])

            def stop_at(pose):
                bearing = math.atan2(center[1] - pose[1], center[0] - pose[0])
                return (abs(angle_difference(bearing, pose[2])) <= facing_tolerance
                        and boundary_distance(pose[:2], bounds) <= distance)

        with self.motion_parameters():
            motion_start=time.monotonic()
            with execution_phase(self.client):
                try:
                    outcome=self.client.navigate(goal,timeout=120.,simulation_time=True,
                        cancelled=lambda:time.monotonic()-start>wall_timeout_s,
                        behavior_tree=str(self.root/'configs/navigate_body.xml'),stop_at=stop_at)
                except (TimeoutError, RuntimeError) as exc:
                    outcome=dict(status='error', arrived=False, reason=str(exc))
            motion_seconds=time.monotonic()-motion_start
        obs,meta=self.observation(save=True);pose=pose_xyyaw(obs.pose)
        position_error=math.dist(pose[:2],goal[:2]);yaw_error=abs(angle_difference(pose[2],goal[2]))
        outcome['arrived']=outcome['arrived'] and position_error<=.03 and yaw_error<=.05
        return {**outcome,'goal_pose':goal,'start_pose':before,'pose':pose,
                'position_error_m':position_error,'yaw_error_rad':yaw_error,
                'motion_wall_seconds':motion_seconds,'overhead_wall_seconds':time.monotonic()-start-motion_seconds,'image_id':meta['image_id'],
                'capture_session_id':meta['capture_session_id'],'episode':obs.episode,'observation_id':obs.observation_id}

    @contextmanager
    def motion_parameters(self):
        from rcl_interfaces.srv import GetParameters,SetParameters
        from rcl_interfaces.msg import Parameter as ParameterMessage
        from rclpy.parameter import Parameter
        settings={'/controller_server':{'FollowPath.desired_linear_vel':.15,'FollowPath.rotate_to_heading_angular_vel':.4,
                  'general_goal_checker.xy_goal_tolerance':.03,'general_goal_checker.yaw_goal_tolerance':.05},
                  '/velocity_smoother':{'max_velocity':[.15,0.,.4],'min_velocity':[-.15,0.,-.4]}}
        previous=[]
        try:
            for node,values in settings.items():
                reader=self.client.create_client(GetParameters,node+'/get_parameters');writer=self.client.create_client(SetParameters,node+'/set_parameters')
                names=list(values);old=self.client.service(reader,GetParameters.Request(names=names)).values;self.client.destroy_client(reader)
                previous.append((writer,[ParameterMessage(name=n,value=v) for n,v in zip(names,old)]))
                response=self.client.service(writer,SetParameters.Request(parameters=[Parameter(n,value=v).to_parameter_msg() for n,v in values.items()]))
                if not all(r.successful for r in response.results):raise RuntimeError('native_motion_parameter_rejected')
            yield
        finally:
            for writer,values in previous:
                self.client.service(writer,SetParameters.Request(parameters=values));self.client.destroy_client(writer)

    def connection(self,portal):
        a,b=portal['approach_poses'];start=[*a['position'],a['yaw']];goal=[*b['position'],b['yaw']]
        result=self.compute_path(start,goal)
        passes=result['status']=='succeeded' and crosses_portal(result.get('path',[]),portal)
        return {'connection_id':portal['id'],'planner':result,'passes_requested_portal':passes,
                'status':'planned_through_portal' if passes else 'detour_or_no_path','live_verified':False}

    def stop(self):
        self.client.set_motion(False)
        for name in ('/navigate_to_pose','/spin','/drive_on_heading','/backup'):
            service=self.client.create_client(CancelGoal,name+'/_action/cancel_goal')
            try:
                if service.wait_for_service(timeout_sec=.5):self.client.service(service,CancelGoal.Request(),2.)
            finally:self.client.destroy_client(service)
        obs=self.client.await_stationary(self.client.get_clock().now().nanoseconds)
        return {'status':'stopped','pose':pose_xyyaw(obs.pose),'episode':obs.episode,'observation_id':obs.observation_id,
                'linear':obs.velocity.linear.x,'angular':obs.velocity.angular.z}

    def close(self):self.client.close()

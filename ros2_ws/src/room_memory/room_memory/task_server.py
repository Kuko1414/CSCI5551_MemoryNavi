"""Run bounded semantic navigation tasks without access to evaluator answers."""
from __future__ import annotations
import hashlib,json,math,re,threading,time
from pathlib import Path
import cv2,numpy as np,rclpy
from rclpy.action import ActionServer,GoalResponse,CancelResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import QoSProfile,DurabilityPolicy
from std_msgs.msg import String
from room_memory_interfaces.action import RunNavigationTask
from room_memory_interfaces.srv import QueryMemory
from .geometry import Geometry,ground_region,bbox_from_1000
from .memory import POLICIES,visible_objects
from .model import ModelClient
from .ros_client import RosClient,OperationCancelled,pose_xyyaw


class EventLog:
    def __init__(self,folder):
        self.folder=folder;folder.mkdir(parents=True,exist_ok=False)
        self.file=(folder/'events.jsonl').open('w');self.t0=time.monotonic()

    def emit(self,event,**fields):
        self.file.write(json.dumps(dict(event=event,elapsed_s=time.monotonic()-self.t0,**fields),ensure_ascii=False,allow_nan=False)+'\n');self.file.flush()

    def close(self,result):
        self.file.close();tmp=self.folder/'result.tmp'
        tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');tmp.replace(self.folder/'result.json')


class TaskServer(Node):
    def __init__(self):
        super().__init__('task_server');self.root=Path(self.declare_parameter('project_root','/project').value)
        self.layout=self.declare_parameter('layout','layout_a').value
        self.profile_name=self.declare_parameter('profile','qwen36_35b').value
        profiles=json.loads((self.root/'configs/models.json').read_text());self.profile=profiles[self.profile_name]
        self.model=ModelClient(self.profile,json.loads((self.root/'configs/model_allowlist.json').read_text()))
        self.profile=self.model.profile  # Record the resolved endpoint, never the API key.
        self.geom=Geometry(self.root/'assets/maps'/f'{self.layout}.geometry.json')
        self.source_manifest={str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sorted(Path(__file__).resolve().parent.glob('*.py'))}
        self.source_manifest['configs/nav2.yaml']=hashlib.sha256((self.root/'configs/nav2.yaml').read_bytes()).hexdigest()
        self.io=RosClient('task_ros_client');self.sim_status=None
        self.create_subscription(String,'/sim/status',self.on_status,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.lock=threading.Lock();self.busy=False
        self.action=ActionServer(self,RunNavigationTask,'/run_navigation_task',self.execute,
                                goal_callback=self.goal,cancel_callback=lambda _:CancelResponse.ACCEPT,
                                callback_group=ReentrantCallbackGroup())

    def on_status(self,msg):self.sim_status=json.loads(msg.data)

    def goal(self,request):
        with self.lock:
            if self.busy or request.policy not in POLICIES or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',request.run_id):return GoalResponse.REJECT
            if not request.instruction.strip() or not 0<request.inference_budget_seconds<=600:return GoalResponse.REJECT
            if (self.root/'results/runs'/request.run_id).exists():return GoalResponse.REJECT
            self.busy=True
        return GoalResponse.ACCEPT

    def execute(self,handle):
        req=handle.request;result=RunNavigationTask.Result();log=None
        spent=0.;calls=0;attempts=0;history=[];visited=[];offset=0;invalid_streak=0
        start=time.monotonic();budget=req.inference_budget_seconds;decision_active=False;phase=None;stop_observation_id=None
        status='failed';reason='uninitialized';epoch=None
        cancelled=lambda:handle.is_cancel_requested or time.monotonic()-start>=600
        def feedback(stage,step,detail=''):
            message=RunNavigationTask.Feedback();message.stage=stage;message.step=step;message.detail=detail
            handle.publish_feedback(message)
        try:
            log=EventLog(self.root/'results/runs'/req.run_id)
            if self.sim_status is None or self.sim_status['world_sha256']!=self.geom.data['world_sha256']:
                raise RuntimeError('simulator_world_identity_not_ready')
            identity=self.model.verify()
            log.emit('start',instruction=req.instruction,policy=req.policy,layout=self.layout,
                     profile=self.profile_name,profile_config=self.profile,model_identity=identity,
                     world_sha256=self.geom.data['world_sha256'],source_manifest=self.source_manifest,
                     inference_budget_s=budget,formal_ready=self.profile['formal_ready'])
            self.io.stop()
            for step in range(20):
                if cancelled():raise OperationCancelled('cancelled_or_wall_timeout')
                if spent>=budget:status='budget_exhausted';reason='online_budget';break
                phase=time.monotonic();decision_active=True;feedback('observe',step)
                obs=self.io.observe(cancelled);pose=pose_xyyaw(obs.pose)
                if epoch is None:epoch=obs.episode
                if obs.episode!=epoch:raise RuntimeError('episode_changed')
                q=QueryMemory.Request();q.policy=req.policy;q.instruction=req.instruction;q.current_room=self.geom.room(*pose[:2]);q.offset=offset
                memory=self.io.service(self.io.memory,q,5.,cancelled)
                if not memory.success:raise RuntimeError(memory.error)
                view=json.loads(memory.context_json);objects=visible_objects(view)
                candidates=self.geom.candidates(visited)
                candidates=sorted(candidates,key=lambda p:math.dist(p['position'],pose[:2]))
                context=dict(instruction=req.instruction,pose=pose,observation_id=obs.observation_id,
                             memory=view,observation_points=candidates,visited_waypoints=visited)
                rgb=np.frombuffer(obs.rgb.data,dtype=np.uint8).reshape(obs.rgb.height,obs.rgb.width,3)
                ok,jpeg=cv2.imencode('.jpg',cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,85])
                if not ok:raise RuntimeError('image_encoding_failed')
                (log.folder/f'observation_{step:02d}.jpg').write_bytes(jpeg.tobytes())
                log.emit('input',step=step,episode=epoch,observation_id=obs.observation_id,pose=pose,
                         memory=view,observation_points=candidates,snapshot_id=memory.snapshot_id,
                         retrieval_s=memory.retrieval_seconds,context_characters=len(json.dumps(context)),
                         image=f'observation_{step:02d}.jpg',selected_rooms=view['selected_room_ids'])
                remaining=min(budget-spent-(time.monotonic()-phase),600-(time.monotonic()-start))
                if remaining<=0:spent+=time.monotonic()-phase;decision_active=False;status='budget_exhausted';reason='context_budget';break
                feedback('infer',step);calls+=1
                try:
                    decision,body=self.model.decide(context,jpeg.tobytes(),history,min(self.profile['request_timeout_seconds'],remaining))
                    log.emit('model_response',step=step,decision=decision,usage=body.get('usage'),response=body)
                    action=decision.get('action');goal=None
                    if action=='navigate':
                        oid=decision.get('object_id')
                        if oid not in objects:raise ValueError('object_id_not_in_visible_memory')
                        o=objects[oid];goal=self.geom.approach(o['position'],pose,o['size'])
                    elif action=='explore':
                        p=next((p for p in candidates if p['id']==decision.get('waypoint_id')),None)
                        if p is None:raise ValueError('invalid_or_visited_waypoint')
                        goal=[*p['position'],math.atan2(p['position'][1]-pose[1],p['position'][0]-pose[0])]
                        if not math.isfinite(self.geom.path_length(pose,goal)):raise ValueError('unreachable_waypoint')
                    elif action=='approach':
                        depth=np.frombuffer(obs.depth.data,dtype='<f4').reshape(obs.depth.height,obs.depth.width)
                        target=ground_region(bbox_from_1000(decision.get('bbox',[])),depth,list(obs.camera_info.k),pose)
                        goal=self.geom.approach(target,pose)
                        log.emit('grounding',observation_id=obs.observation_id,target_point=target,goal=goal)
                    elif action=='look':
                        degrees=decision.get('degrees')
                        if degrees not in (-90,90,180):raise ValueError('invalid_look_angle')
                        goal=[pose[0],pose[1],pose[2]+math.radians(degrees)]
                    elif action=='retrieve_more':
                        if req.policy!='selective' or not view['has_more']:raise ValueError('no_more_memory')
                    elif action!='stop':raise ValueError('unknown_action')
                    invalid_streak=0
                except Exception as exc:
                    spent+=time.monotonic()-phase;decision_active=False;invalid_streak+=1
                    log.emit('decision_error',step=step,error=str(exc),online_seconds=spent)
                    history.append(dict(action={'action':'invalid'},outcome={'error':str(exc)}))
                    if invalid_streak>1:raise RuntimeError('repeated_invalid_decision') from exc
                    continue
                spent+=time.monotonic()-phase;decision_active=False
                if cancelled():raise OperationCancelled('cancelled_or_wall_timeout')
                if spent>budget:status='budget_exhausted';reason='online_budget';break
                phase=time.monotonic();decision_active=True
                fresh=self.io.observe(cancelled)
                spent+=time.monotonic()-phase;decision_active=False
                if fresh.episode!=epoch:raise OperationCancelled('episode_changed_during_inference')
                if spent>budget:status='budget_exhausted';reason='online_budget';break
                if action=='stop':status='stopped';reason='model_declared_done';stop_observation_id=obs.observation_id;break
                if action=='retrieve_more':
                    offset+=1;history.append(dict(action=decision,outcome={'memory_expanded':True}));continue
                feedback('navigate',step,json.dumps(goal));attempts+=1;navstart=time.monotonic()
                outcome=self.io.navigate(goal,timeout=min(120.,max(1.,600-(time.monotonic()-start))),cancelled=cancelled)
                log.emit('navigation',step=step,goal=goal,result=outcome,wall_seconds=time.monotonic()-navstart)
                if action=='explore':visited.append(decision['waypoint_id'])
                history.append(dict(action=decision,outcome=outcome))
            else:status='action_limit';reason='twenty_model_calls'
        except OperationCancelled as exc:status='cancelled';reason=str(exc)
        except Exception as exc:status='failed';reason=str(exc);self.get_logger().error(reason)
        finally:
            if decision_active:spent+=time.monotonic()-phase
            try:self.io.stop()
            except Exception as exc:status='failed';reason+=';stop_failed:'+str(exc)
            result.status=status;result.reason=reason;result.inference_seconds=spent
            result.model_calls=calls;result.navigation_attempts=attempts
            if log:
                result.log_path=str(log.folder)
                record=dict(status=status,reason=reason,policy=req.policy,instruction=req.instruction,
                            episode=epoch,online_seconds=spent,model_calls=calls,navigation_attempts=attempts,
                            wall_seconds=time.monotonic()-start,stop_observation_id=stop_observation_id,formal_ready=self.profile['formal_ready'])
                log.emit('terminal',**record);log.close(record)
            with self.lock:self.busy=False
        if handle.is_cancel_requested:handle.canceled()
        elif status=='stopped':handle.succeed()
        else:handle.abort()
        return result


def main(args=None):
    rclpy.init(args=args);node=TaskServer();executor=MultiThreadedExecutor(num_threads=4);executor.add_node(node)
    try:executor.spin()
    finally:executor.shutdown();node.io.close();node.destroy_node();rclpy.shutdown()

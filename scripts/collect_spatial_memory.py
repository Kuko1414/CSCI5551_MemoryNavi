#!/usr/bin/env python3
"""Offline catalog and evidence controller; does not edit or save the world.

Run as the sole external controller in an isolated ROS/Webots session.
Robot placement here collects ideal-memory evidence, not navigation success.
"""
import argparse,copy,json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import rclpy
from room_memory.sim_bridge import SimBridge
from room_memory.spatial_export import export_scene,declared_children,quaternion
from room_memory.world_map import local_transform
from spatial_memory.frames import atomic_json,json_bytes,sha256
from spatial_memory.geometry import clearance,room_for


class Collector(SimBridge):
    def __init__(self,robot,out,object_ids=None,evidence_prefix='e'):
        super().__init__(robot)
        self.out=Path(out);self.out.mkdir(parents=True,exist_ok=True)
        self.phase='initial';self.views=[];self.index=0;self.evidence={};self.failures=[]
        self.object_ids=set(object_ids) if object_ids else None;self.evidence_prefix=evidence_prefix
        self.initial_position=self.body.getField('translation').getSFVec3f()
        self.initial_rotation=self.body.getField('rotation').getSFRotation()
        origin=self.out/'initial_robot_pose.json'
        if origin.exists():
            initial=json.loads(origin.read_text());self.initial_position=initial['position'];self.initial_rotation=initial['rotation']
        else:atomic_json(origin,{'position':self.initial_position,'rotation':self.initial_rotation,'source':'collection_entry_pose'})

    def place(self,view):
        from types import SimpleNamespace as S
        self.reset(S(x=view['position'][0],y=view['position'][1],yaw=view['yaw']),S())

    def prepare(self):
        self.records,self.objects=export_scene(self.robot,self.root)
        self.scene_states=[]
        def remember(node,parent_matrix):
            if node.getDef() in ('ROBOT','FLOOR'):return
            if node.isProto():
                state={}
                actual=np.linalg.inv(parent_matrix)@np.asarray(node.getPose()).reshape(4,4)
                q=np.array(quaternion(actual));length=np.linalg.norm(q[:3])
                rotation=[0.,0.,1.,0.] if length<1e-10 else [*(q[:3]/length).tolist(),float(2*np.arctan2(length,q[3]))]
                for name in ('translation','rotation'):
                    f=node.getField(name)
                    if f:state[name]=actual[:3,3].tolist() if name=='translation' else rotation
                if node.getTypeName()=='Door':state['position']=node.getField('position').getSFFloat()
                if state:self.scene_states.append((node,state))
                return
            matrix=parent_matrix@local_transform(node) if node.getBaseTypeName() in ('Pose','Transform','Solid') else parent_matrix
            for _,child in declared_children(node):remember(child,matrix)
        remember(self.robot.getRoot(),np.eye(4))
        g=self.records['geometry.json'];self.world_hash=g['world_sha256']
        for room in g['rooms']:
            if self.object_ids is not None:continue
            waypoints=[p for p in g['waypoints'] if p['room_id']==room['id']]
            for p in waypoints[:2]:
                for angle in range(0,360,60):
                    self.views.append(dict(kind='room_context',room_id=room['id'],candidate_object_ids=[],
                                           position=p['position'],yaw=math.radians(angle),waypoint_id=p['id']))
        for obj in self.objects:
            if self.object_ids is not None and obj['id'] not in self.object_ids:continue
            if obj['size'] is None or obj['room_id'] is None:continue
            pos=obj['position'];sx,sy=obj['size'][:2];candidates=[]
            for angle in np.linspace(0,2*math.pi,16,endpoint=False):
                n=np.array([math.cos(angle),math.sin(angle)])
                boundary=np.array(pos[:2])+np.sign(n)*np.array([sx,sy])/2
                point=boundary+.8*n
                if room_for(point,g['rooms'])[0]!=obj['room_id']:continue
                gap=clearance(point,g)
                if gap<g['robot_radius']+.02:continue
                candidates.append((gap,point.tolist(),math.atan2(pos[1]-point[1],pos[0]-point[0])))
            if candidates:
                _,p,yaw=max(candidates,key=lambda c:c[0])
                self.views.append(dict(kind='object_candidate',room_id=obj['room_id'],candidate_object_ids=[obj['id']],position=p,yaw=yaw))
        for name,value in self.records.items():
            p=self.out/'draft'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(json_bytes(value))
        atomic_json(self.out/'capture_plan.json',{'views':self.views,'count':len(self.views),'navigation_result':False})
        if self.views:self.place(self.views[0]);self.phase='capturing'
        else:self.finish()

    def finish(self):
        atomic_json(self.out/'captured_evidence.json',{'schema_version':2,'records':self.evidence})
        atomic_json(self.out/'capture_failures.json',self.failures)
        self.body.getField('translation').setSFVec3f(self.initial_position)
        self.body.getField('rotation').setSFRotation(self.initial_rotation)
        self.body.resetPhysics();self.phase='restoring';self.restore_tick=self.tick

    def restore_after_contact(self):
        for node,state in self.scene_states:
            for name,value in state.items():
                f=node.getField(name)
                if name=='translation':f.setSFVec3f(value)
                elif name=='rotation':f.setSFRotation(value)
                else:f.setSFFloat(value)
            if node.getBaseTypeName() in ('Solid','Robot'):node.resetPhysics()

    def step(self):
        super().step()
        if self.latest is None:return
        if self.phase=='initial' and self.tick>=40:self.prepare();return
        if self.phase=='capturing':
            if self.after_reset<25 or self.tick%5:return
            pose,rgb,depth,info,oid,vel=self.latest
            stopped=math.hypot(vel.linear.x,vel.linear.y)<=.025 and abs(vel.angular.z)<=.08
            view=self.views[self.index]
            if self.contact_count or (not stopped and self.after_reset>100):
                self.failures.append({'view':self.index,'reason':'contact' if self.contact_count else 'not_stationary','plan':view})
                if self.contact_count:self.restore_after_contact()
            elif stopped:
                rgb_array=np.frombuffer(rgb.data,np.uint8).reshape(rgb.height,rgb.width,3)
                dep=np.frombuffer(depth.data,'<f4').reshape(depth.height,depth.width)
                meta=copy.deepcopy(self.latest_frame_metadata);meta['source_kind']='evidence_capture'
                try:saved=self.frame_store.put(rgb_array,dep,meta)
                except Exception:
                    atomic_json(self.out/'failed_frame_metadata.json',meta);raise
                eid=f'{self.evidence_prefix}{self.index:04d}'
                self.evidence[eid]=dict(id=eid,image_id=saved['image_id'],
                    frame_path=f'evidence/images/{saved["image_id"]}/frame.json',room_id=view['room_id'],
                    object_ids=[],candidate_object_ids=view['candidate_object_ids'],review_status='unverified',
                    capture_kind=view['kind'],requested_view=view,
                    note='Geometric candidate only; visibility has not been inferred from projection.')
            else:return
            self.index+=1
            if self.index%10==0:atomic_json(self.out/'capture_progress.json',{'done':self.index,'total':len(self.views),'saved':len(self.evidence),'failed':len(self.failures)})
            if self.index==len(self.views):self.finish()
            else:self.place(self.views[self.index])
        elif self.phase=='restoring' and self.tick-self.restore_tick>=30:
            assert sha256(self.root/'assets/worlds/complete_apartment.wbt')==self.world_hash
            atomic_json(self.out/'collection_complete.json',{'saved_frames':len(self.evidence),'failed_views':len(self.failures),
                'objects':len(self.objects),'rooms':len(self.records['geometry.json']['rooms']),
                'connections':len(self.records['topology.json']['edges']),'world_unchanged':True,
                'scope':'offline evidence collection; not a navigation experiment','robot_restored':True})
            self.phase='done'


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--objects',nargs='+');p.add_argument('--evidence-prefix',default='e');args,ros_args=p.parse_known_args()
    from controller import Supervisor
    robot=Supervisor();rclpy.init(args=ros_args);node=Collector(robot,args.output,args.objects,args.evidence_prefix)
    try:
        while rclpy.ok() and robot.step(node.timestep)!=-1:
            rclpy.spin_once(node,timeout_sec=0.);node.step()
    finally:
        for motor in node.motors:motor.setVelocity(0.)
        node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()

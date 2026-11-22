"""Explicit evaluation controller: scene reset and hidden live target geometry."""
import argparse,json,math,re
from pathlib import Path
import numpy as np
import rclpy
from std_msgs.msg import String
from rclpy.qos import QoSProfile,DurabilityPolicy
from .sim_bridge import SimBridge
from .spatial_export import local_transform,object_collision_vertices,quaternion
from spatial_memory.frames import pose_matrix,sha256
from spatial_memory.snapshot import Snapshot


def resolve_node(robot,key):
    node=robot.getRoot();parent=np.eye(4)
    if not re.fullmatch(r'root(?:/children\[\d+\])+',key):raise ValueError('invalid_scene_selector')
    for index in map(int,re.findall(r'children\[(\d+)\]',key)):
        if node.getBaseTypeName() in ('Pose','Transform','Solid'):parent=parent@local_transform(node)
        node=node.getField('children').getMFNode(index)
    return node,parent


def set_world_pose(node,parent,pose):
    local=np.linalg.inv(parent)@pose_matrix(pose['position'],pose['orientation_xyzw'])
    q=np.array(quaternion(local));n=np.linalg.norm(q[:3])
    rotation=[0.,0.,1.,0.] if n<1e-10 else [*(q[:3]/n).tolist(),float(2*np.arctan2(n,q[3]))]
    for name,value in [('translation',local[:3,3].tolist()),('rotation',rotation)]:
        f=node.getField(name)
        if f:
            if name=='translation':f.setSFVec3f(value)
            else:f.setSFRotation(value)
    if node.getBaseTypeName() in ('Solid','Robot'):node.resetPhysics()


class EvaluationBridge(SimBridge):
    def __init__(self,robot,snapshot,answer_path):
        super().__init__(robot)
        self.snapshot=Snapshot(snapshot, verify=False);self.answers=json.loads(Path(answer_path).read_text())
        if self.snapshot.manifest['world_sha256']!=self.scene['world_sha256']:raise ValueError('world_version_mismatch')
        if self.answers['snapshot_id']!=self.snapshot.manifest['snapshot_id']:raise ValueError('answer_snapshot_mismatch')
        self.target_ids=sorted({oid for a in self.answers['answers'].values() for oid in a['acceptable_target_ids']})
        self.pub_truth=self.create_publisher(String,'/evaluation/scene_truth',20)
        self.pub_ready=self.create_publisher(String,'/evaluation/state',QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.ready=False;self.target_geometry={};self.state={'status':'starting'}
        self.restore_environment()

    def restore_environment(self):
        for obj in self.snapshot.objects.values():
            node,parent=resolve_node(self.robot,obj['source']['source_key'])
            if node.getTypeName()!=obj['source']['proto_type']:raise ValueError('instance_selector_mismatch')
            set_world_pose(node,parent,obj['source_pose'])
        registry=json.loads((self.snapshot.root/'registry.json').read_text())
        for entry in registry['doors']:
            node,_=resolve_node(self.robot,entry['source_key'])
            node.getField('position').setSFFloat(entry['door_angle_rad']);node.resetPhysics()
        self.ready=False;self.ready_after=self.tick+40;self.restore_deadline=self.tick+350
        self.state={'status':'resetting','episode':self.episode,'capture_session_id':self.capture_session_id,
                    'snapshot_id':self.snapshot.manifest['snapshot_id']}
        self.pub_ready.publish(String(data=json.dumps(self.state)))

    def reset(self,request,response):
        result=super().reset(request,response)
        if hasattr(self,'snapshot'):self.restore_environment()
        return result

    def capture_shapes(self):
        self.target_geometry={}
        for oid in self.target_ids:
            obj=self.snapshot.objects[oid];node,_=resolve_node(self.robot,obj['source']['source_key'])
            vertices,unknown=object_collision_vertices(node)
            if not len(vertices) or unknown:raise ValueError('target_geometry_unavailable:'+oid)
            self.target_geometry[oid]=(node,vertices)

    def step(self):
        super().step()
        if not hasattr(self,'snapshot') or self.latest is None or self.tick%5:return
        if not self.ready and self.tick>=self.ready_after:
            drift=[]
            for oid in self.target_ids:
                obj=self.snapshot.objects[oid];node,_=resolve_node(self.robot,obj['source']['source_key'])
                position=np.asarray(node.getPose()).reshape(4,4)[:3,3]
                delta=float(np.linalg.norm(position-obj['source_pose']['position']))
                matrix=np.asarray(node.getPose()).reshape(4,4)
                dot=abs(float(np.dot(quaternion(matrix),obj['source_pose']['orientation_xyzw'])))
                angle=2*math.acos(min(1.,dot))
                if delta>.03 or angle>.05:drift.append({'id':oid,'position_shift_m':delta,'orientation_shift_rad':angle})
            if not drift:
                self.capture_shapes();self.ready=True;self.state.update(status='ready',target_drift=[])
            elif self.tick>=self.restore_deadline:self.state.update(status='baseline_mismatch',target_drift=drift)
            self.pub_ready.publish(String(data=json.dumps(self.state)))
        if not self.ready:return
        objects={}
        for oid,(node,local) in self.target_geometry.items():
            t=np.asarray(node.getPose()).reshape(4,4);v=local@t[:3,:3].T+t[:3,3]
            objects[oid]={'aabb':[v.min(axis=0).tolist(),v.max(axis=0).tolist()]}
        pose,_,_,_,oid,velocity=self.latest;q=pose.pose.orientation;p=pose.pose.position
        row={'capture_session_id':self.capture_session_id,'episode':self.episode,'image_id':self.latest_frame_metadata['image_id'],
             'observation_id':oid,'sim_time':self.robot.getTime(),'pose':[p.x,p.y,math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))],
             'speed':math.hypot(velocity.linear.x,velocity.linear.y),'angular_speed':velocity.angular.z,
             'contact_count':self.contact_count,'path_length_m':self.path_length,'objects':objects}
        self.pub_truth.publish(String(data=json.dumps(row,allow_nan=False)))


def main():
    p=argparse.ArgumentParser();p.add_argument('--snapshot',required=True);p.add_argument('--answers',required=True);a,ros_args=p.parse_known_args()
    from controller import Supervisor
    robot=Supervisor();rclpy.init(args=ros_args);node=EvaluationBridge(robot,a.snapshot,a.answers)
    try:
        while rclpy.ok() and robot.step(node.timestep)!=-1:rclpy.spin_once(node,timeout_sec=0.);node.step()
    finally:
        for m in node.motors:m.setVelocity(0.)
        node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()

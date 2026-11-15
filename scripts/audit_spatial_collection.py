#!/usr/bin/env python3
"""Read-only post-collection geometry audit and ordinary sensor controller."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import rclpy
from room_memory.sim_bridge import SimBridge
from room_memory.spatial_export import export_scene
from spatial_memory.frames import atomic_json


class Audit(SimBridge):
    def __init__(self,robot,out):super().__init__(robot);self.out=Path(out);self.audited=False
    def step(self):
        super().step()
        if self.audited or self.tick<30:return
        records,objects=export_scene(self.robot,self.root)
        for name,value in records.items():atomic_json(self.out/'audited_catalog'/name,value)
        old={o['id']:o for p in (self.out/'draft/rooms').glob('*.json') for o in json.loads(p.read_text())['objects']}
        old.update({o['id']:o for o in json.loads((self.out/'draft/unassigned.json').read_text())['objects']})
        rows=[]
        for o in objects:
            prev=old[o['id']]
            assert o['source']['source_key']==prev['source']['source_key']
            delta=float(np.linalg.norm(np.array(o['source_pose']['position'])-prev['source_pose']['position']))
            dot=abs(float(np.dot(o['source_pose']['orientation_xyzw'],prev['source_pose']['orientation_xyzw'])))
            angle=float(2*np.arccos(min(1.,dot)))
            rows.append(dict(id=o['id'],position_shift_m=delta,orientation_shift_rad=angle))
        atomic_json(self.out/'post_collection_geometry.json',{'objects':len(objects),'max_position_shift_m':max(r['position_shift_m'] for r in rows),
            'removed_geometric_primitives':sorted(set(old)-{o['id'] for o in objects}),
            'shifted_over_1mm':[r for r in rows if r['position_shift_m']>.001],
            'rotated_over_0_01rad':[r for r in rows if r['orientation_shift_rad']>.01],
            'rows':rows,'current_connections':records['topology.json']['edges']})
        self.audited=True


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a,ros_args=p.parse_known_args()
    from controller import Supervisor
    robot=Supervisor();rclpy.init(args=ros_args);node=Audit(robot,a.output)
    try:
        while rclpy.ok() and robot.step(node.timestep)!=-1:rclpy.spin_once(node,timeout_sec=0.);node.step()
    finally:
        for motor in node.motors:motor.setVelocity(0.)
        node.destroy_node();rclpy.shutdown()

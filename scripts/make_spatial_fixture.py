#!/usr/bin/env python3
"""Create a tiny synthetic interchange fixture, never navigation evidence."""
import argparse,hashlib,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as S
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from spatial_memory.frames import FrameStore,frame_metadata
from spatial_memory.snapshot import publish_snapshot


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='tests/fixtures/spatial_memory_v2');a=parser.parse_args()
    records={};assets={};rooms=[];evidence={};world=hashlib.sha256(b'synthetic_fixture').hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        store=FrameStore(tmp)
        for i in range(2):
            rid=f'r{i}';oid='o'+hashlib.sha256(rid.encode()).hexdigest()[:12]
            poly=[[i*3,0],[i*3+3,0],[i*3+3,3],[i*3,3]];bounds=[i*3,0,i*3+3,3]
            pose=S(header=S(frame_id='map'),pose=S(position=S(x=float(i*3+1),y=1.,z=.1),orientation=S(x=0.,y=0.,z=0.,w=1.)))
            info=S(header=S(frame_id='camera_optical_frame',stamp=S(sec=i+1,nanosec=0)),width=640,height=480,
                   k=[400.,0.,320.,0.,400.,240.,0.,0.,1.],p=[400.,0.,320.,0.,0.,400.,240.,0.,0.,0.,1.,0.],d=[0.]*5,distortion_model='plumb_bob')
            frame=frame_metadata('synthetic_fixture',world,'f'*32,1,i+1,pose,info,'synthetic_fixture')
            saved=store.put(np.full((480,640,3),60+i*80,np.uint8),np.full((480,640),2.+i,np.float32),frame)
            for p in (Path(tmp)/saved['image_id']).iterdir():assets[f'evidence/images/{saved["image_id"]}/{p.name}']=p
            eid=f'e{i}';evidence[eid]={'id':eid,'image_id':saved['image_id'],'frame_path':f'evidence/images/{saved["image_id"]}/frame.json',
                'room_id':rid,'object_ids':[],'candidate_object_ids':[oid],'review_status':'unverified','note':'Synthetic uniform RGB/depth, not a rendering of the object.'}
            obj={'schema_version':2,'record_type':'object','id':oid,'room_id':rid,'label':'synthetic marker','aliases':['fixture'],
                 'position':[i*3+2.,1.,.5],'size':[.2,.2,1.],'frame_id':'map','position_reference':'collision_aabb_center',
                 'source_pose':{'position':[i*3+2.,1.,0.],'orientation_xyzw':[0.,0.,0.,1.]},
                 'geometry':{'aabb':[[i*3+1.9,.9,0],[i*3+2.1,1.1,1]],'status':'synthetic'},'attributes':{},'relations':[],
                 'evidence_ids':[],'evidence_status':'synthetic_not_verified','source':{'method':'synthetic_fixture'},'timestamp':{'simulation_seconds':0}}
            records[f'rooms/{rid}.json']={'schema_version':2,'record_type':'room','room_id':rid,'label':f'fixture room {i}',
                'aliases':[],'bounds':bounds,'polygon':poly,'objects':[obj],'evidence_ids':[],'evidence_status':'synthetic_not_verified'}
            rooms.append({'id':rid,'bounds':bounds,'polygon':poly})
        edge={'id':'p0','rooms':['r0','r1'],'center':[3.,1.5],'width':1.,'approach_poses':[
            {'room_id':'r0','position':[2.4,1.5],'yaw':0.},{'room_id':'r1','position':[3.6,1.5],'yaw':3.141592653589793}],
            'status':'synthetic','direction':'bidirectional','traversability':{'status':'fixture_only','live_verified':False}}
        records.update({'geometry.json':{'schema_version':2,'record_type':'public_geometry','layout_id':'synthetic_fixture',
            'frame_id':'map','world_sha256':world,'bounds':[0,0,6,3],'resolution':.05,'robot_radius':.22,
            'rooms':rooms,'obstacles':[],'portals':[edge],'waypoints':[]},
            'topology.json':{'schema_version':2,'edges':[edge]},'evidence.json':{'schema_version':2,'records':evidence}})
        dest=publish_snapshot(a.output,records,{'schema_version':2,'layout_id':'synthetic_fixture','frame_id':'map',
            'world_sha256':world,'map_sha256':world,'source':'synthetic_fixture','coverage':{'registered_objects':2,'regions':2,'verified_objects':0}},assets=assets)
        print(dest)


if __name__=='__main__':main()

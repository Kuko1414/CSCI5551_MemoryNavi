#!/usr/bin/env python3
"""Create public task definitions and separate hidden answers before model trials."""
import argparse,json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from spatial_memory import Snapshot
from spatial_memory.frames import json_bytes


def build(snapshot):
    objs=list(snapshot.objects.values())
    def select(label,room=None,attribute=None):
        rows=[o for o in objs if o['label']==label and (room is None or o['room_id']==room)
              and (attribute is None or all(o['attributes'].get(k)==v for k,v in attribute.items()))]
        if not rows:raise ValueError('missing_task_annotation:'+str((label,room,attribute)))
        return sorted(rows,key=lambda o:o['id'])
    fridge=select('fridge','r3');tv=select('television','r0');sofas=select('sofa','r0')
    west=select('bed','r6');east=select('bed','r7');monitor=select('monitor','r6')
    black_chair=select('armchair',attribute={'color':'black'});white_cabinet=select('cabinet','r7',{'color':'white'})
    lamps=[o for o in objs if o['room_id']=='r6' and any(r['relation']=='on' for r in o['relations'])]
    if not lamps:raise ValueError('missing_verified_on_relation')
    lamp=sorted(lamps,key=lambda o:o['id'])[0];table=snapshot.objects[next(r['object_id'] for r in lamp['relations'] if r['relation']=='on')]
    spec=[
      ('P01','pilot','direct','去厨房找一台烤箱，嵌入式烤箱或台面微波炉均可。',select('oven','r3'),'r6'),
      ('P02','pilot','room','去东侧卧室找到单人扶手椅。',select('armchair','r7'),'r0'),
      ('P03','pilot','attribute','去西侧卧室找到白色储物柜。',select('cabinet','r6',{'color':'white'}),'r3'),
      ('P04','pilot','direct','去西侧卧室找到书桌。',select('desk','r6'),'r7'),
      ('T01','comparison','direct','去厨房找到冰箱。',fridge,'r6'),
      ('T02','comparison','direct','去客厅找到壁挂电视。',tv,'r3'),
      ('T03','comparison','synonym','去客厅找到多人长沙发（couch），不是单人扶手椅。',sofas,'r7'),
      ('T04','comparison','synonym','去西侧卧室找到电脑显示器（monitor）。',monitor,'r0'),
      ('T05','comparison','room','去西侧卧室找到床。',west,'r3'),
      ('T06','comparison','room','去东侧卧室找到床。',east,'r0'),
      ('T07','comparison','attribute','找到黑色单人扶手椅，不是多人长沙发。',black_chair,'r6'),
      ('T08','comparison','attribute','去东侧卧室找到白色储物柜。',white_cabinet,'r3'),
      ('T09','comparison','relation','去西侧卧室找到放在床边小桌上的灯。',[lamp],'r0'),
      ('T10','comparison','relation','去西侧卧室找到放着灯的床边小桌。',[table],'r7')]
    tasks=[];answers={}
    for i,(task_id,split,category,prompt,targets,start_room) in enumerate(spec):
        point=next(p for p in snapshot.geometry['waypoints'] if p['room_id']==start_room)
        task={'id':task_id,'split':split,'category':category,'instruction':prompt+'请靠近至目标水平边界0.75米内，用当前相机确认后停车并报告完成情况。',
              'start':[*point['position'],(i%4)*math.pi/2], 'start_waypoint_id':point['id'],
              'snapshot_id':snapshot.manifest['snapshot_id'],'world_sha256':snapshot.manifest['world_sha256']}
        tasks.append(task)
        answers[task_id]={'acceptable_target_ids':[o['id'] for o in targets],
                         'evidence_ids':sorted({eid for o in targets for eid in o['evidence_ids']}),
                         'qualification':'pending_geometry_and_initial_view_check'}
    return {'schema_version':2,'scope':'phase2_single_model','frozen_for_model_trials':False,
            'snapshot_id':snapshot.manifest['snapshot_id'],'tasks':tasks}, {'schema_version':2,'snapshot_id':snapshot.manifest['snapshot_id'],'answers':answers}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--snapshot',default='memory/complete_apartment/snapshot_v1');p.add_argument('--output',default='evaluation/phase2');a=p.parse_args()
    public,private=build(Snapshot(a.snapshot));out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    (out/'tasks.json').write_bytes(json_bytes(public));(out/'answers.private.json').write_bytes(json_bytes(private))
    print('Created 4 pilot and 10 comparison task definitions; geometry/visibility qualification remains explicit.')

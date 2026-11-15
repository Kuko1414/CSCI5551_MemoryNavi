#!/usr/bin/env python3
"""Plan-only task and portal checks; no model calls and no robot movement."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from spatial_memory import Snapshot
from evaluation.ros_io import RosIO


def main():
    p=argparse.ArgumentParser();p.add_argument('--container',default='csci5551-room-memory');p.add_argument('--output',required=True)
    p.add_argument('--snapshot',default='memory/complete_apartment/snapshot_v1');p.add_argument('--tasks',default='evaluation/phase2/tasks.json')
    p.add_argument('--answers',default='evaluation/phase2/answers.private.json');a=p.parse_args()
    snapshot=Snapshot(a.snapshot);public=json.loads(Path(a.tasks).read_text());private=json.loads(Path(a.answers).read_text())
    if public['snapshot_id']!=snapshot.manifest['snapshot_id'] or private['snapshot_id']!=public['snapshot_id']:
        raise ValueError('snapshot_task_version_mismatch')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False);tasks=public['tasks']
    answers=private['answers'];io=RosIO(a.container);rows=[]
    for task in tasks:
        candidates=[]
        for oid in answers[task['id']]['acceptable_target_ids']:
            obj=snapshot.objects[oid]
            result=io.call({'operation':'plan_approach','target':{'aabb':obj['geometry']['aabb'],'source_ref':oid},
                           'start':task['start'],'timeout_s':15.,'max_plan_attempts':4},timeout=40)
            candidates.append({'target_id':oid,'result':result})
        row={'task_id':task['id'],'start_was_virtual':True,'model_calls':0,'actual_navigation':False,
             'has_planned_candidate':any(x['result']['status']=='ready' for x in candidates),'targets':candidates}
        rows.append(row);(out/(task['id']+'.json')).write_text(json.dumps(row,indent=2)+'\n')
        print(task['id'],row['has_planned_candidate'],flush=True)
    portals=[]
    for portal in snapshot.topology['edges']:
        result=io.call({'operation':'check_connection','connection':portal},timeout=30);portals.append(result)
    summary={'snapshot_id':snapshot.manifest['snapshot_id'],'tasks':rows,'connections':portals,
             'scope':'live Nav2 planning checks only; visibility, starts and physical execution still need qualification'}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()

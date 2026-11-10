"""Independent terminal scoring; never imported by the online navigation policy."""
import math


def distance_to_boundary(pose,obj):
    x,y=obj['position'][:2];sx,sy=obj['size'][:2]
    return math.hypot(max(abs(pose[0]-x)-sx/2,0),max(abs(pose[1]-y)-sy/2,0))


def score(result,telemetry,obj,mode='model'):
    epoch=result.get('episode');rows=[t for t in telemetry if t['episode']==epoch]
    if result['status']!='stopped':
        return dict(success=False,score_available=True,metric_evidence_available=bool(rows),
                    reason=result['reason'],mode=mode,requested_stop=False,
                    path_length_m=rows[-1]['path_length_m'] if rows else None,
                    contact_count=max((t['contact_count'] for t in rows),default=None))
    oid=result.get('stop_observation_id')
    frame=next((t for t in rows if t['observation_id']==oid),None)
    if frame is None:return dict(success=False,score_available=False,reason='missing_stop_frame')
    distance=distance_to_boundary(frame['pose'],obj)
    collisions=max((t['contact_count'] for t in rows),default=0)
    pixels=frame['visible_pixels'].get(obj['id'],0)
    stopped=abs(frame['speed'])<=.025 and abs(frame['angular_speed'])<=.08
    intended_stop=result['status']=='stopped'
    within_budget=result['status'] not in ('budget_exhausted','cancelled','failed','action_limit')
    return dict(success=bool(intended_stop and within_budget and distance<=.75+1e-9 and pixels>=64 and stopped and collisions==0),
                score_available=True,mode=mode,distance_m=distance,visible_pixels=pixels,contact_count=collisions,
                stationary=stopped,requested_stop=intended_stop,path_length_m=frame['path_length_m'],
                stop_observation_id=oid,reason=result['reason'])

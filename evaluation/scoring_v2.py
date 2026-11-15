"""Score a terminal record from live hidden truth and separately reviewed RGB."""
import math
from spatial_memory.approach import boundary_distance


def score_episode(result,truth,acceptable_target_ids,visibility=None):
    rows=[r for r in truth if r.get('capture_session_id')==result.get('capture_session_id') and r.get('episode')==result.get('episode')]
    base={'success':False,'scope':result.get('mode','research'),'visibility_status':'not_reviewed',
          'contact_count':max((r.get('contact_count',0) for r in rows),default=None),'score_available':bool(rows)}
    if result.get('mode')=='mock':return {**base,'reason':'mock_not_navigation_evidence'}
    if result.get('status')!='completed' or result.get('requested_finish') is not True:
        return {**base,'reason':result.get('termination_reason','no_explicit_completion')}
    frame=next((r for r in rows if r.get('image_id')==result.get('confirmation_image_id')),None)
    stop=next((r for r in rows if r.get('observation_id')==result.get('stop_observation_id')),None)
    if frame is None or stop is None:return {**base,'score_available':False,'reason':'missing_confirmation_or_stop_frame'}
    if stop['sim_time']<frame['sim_time']:return {**base,'reason':'stop_precedes_confirmation'}
    between=[r for r in rows if frame['sim_time']<=r['sim_time']<=stop['sim_time']]
    if any(r.get('speed',math.inf)>.025 or abs(r.get('angular_speed',math.inf))>.08 for r in between):
        return {**base,'reason':'motion_after_confirmation'}
    motion_end=result.get('last_motion_end_sim_time')
    if not isinstance(motion_end,(int,float)) or not math.isfinite(motion_end):return {**base,'score_available':False,'reason':'missing_motion_history'}
    if motion_end>frame['sim_time']:return {**base,'reason':'stale_confirmation'}
    distances={oid:boundary_distance(frame['pose'][:2],frame['objects'][oid]['aabb'])
               for oid in acceptable_target_ids if oid in frame.get('objects',{})}
    if not distances:return {**base,'score_available':False,'reason':'missing_live_target_geometry'}
    eligible=[oid for oid,d in distances.items() if d<=.75+1e-9]
    base.update(distance_m=min(distances.values()),distances=distances,geometric_candidates=eligible,
                path_length_m=stop.get('path_length_m'),confirmation_image_id=frame['image_id'])
    if base['contact_count']!=0:return {**base,'reason':'contact'}
    if not eligible:return {**base,'reason':'outside_target_distance'}
    if not visibility:return {**base,'reason':'pending_visibility_review','visibility_status':'pending_review'}
    if visibility.get('image_id')!=frame['image_id']:return {**base,'reason':'review_frame_mismatch'}
    verified=visibility.get('status')=='visible_correct' and visibility.get('object_id') in eligible
    return {**base,'success':verified,'reason':'verified' if verified else 'wrong_or_unverified_target',
            'visibility_status':visibility.get('status','unverifiable')}

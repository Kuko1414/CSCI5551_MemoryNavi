"""Score a terminal record from live hidden truth and separately reviewed RGB."""
import math
from spatial_memory.approach import boundary_distance, point_in_polygon


def score_episode(result,truth,acceptable_target_ids,visibility=None):
    return _score(result, truth, acceptable_target_ids, visibility)


def score_room_photo(result, truth, acceptable_target_ids, rooms, target_rooms, saw_frame, visibility=None):
    """A fresh, identifiable photo after entering the target room from another room."""
    return _score(result, truth, acceptable_target_ids, visibility, rooms=rooms,
                  target_rooms=target_rooms, saw_frame=saw_frame)


def _interior_room(pose, rooms):
    # Delivery requires entry. A shared boundary or a nearest-room fallback cannot establish it.
    matches = []
    for room in rooms:
        poly = room['polygon']
        if not point_in_polygon(pose[:2], poly):
            continue
        x, y = pose[:2]
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
            if (abs((x-ax)*(by-ay) - (y-ay)*(bx-ax)) < 1e-8 and
                    min(ax,bx)-1e-8 <= x <= max(ax,bx)+1e-8 and min(ay,by)-1e-8 <= y <= max(ay,by)+1e-8):
                break
        else:
            matches.append(room['id'])
    return matches[0] if len(matches) == 1 else None


def _score(result, truth, acceptable_target_ids, visibility, *, rooms=None, target_rooms=None, saw_frame=False):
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
    if rooms is None:
        eligible=[oid for oid,d in distances.items() if d<=.75+1e-9]
    else:
        base.update(assessment='room_photo', distance_m=min(distances.values()), distances=distances)
        if (result.get('cleanup_stop') or {}).get('status')!='stopped':
            return {**base,'reason':'independent_stop_missing'}
        if not saw_frame or not str(result.get('report') or '').strip():
            return {**base,'reason':'missing_view_or_visual_report'}
        start_room = _interior_room(rows[0]['pose'], rooms)
        frame_room = _interior_room(frame['pose'], rooms)
        stop_room = _interior_room(stop['pose'], rooms)
        base.update(start_room=start_room, capture_room=frame_room, stop_room=stop_room)
        if not start_room or not frame_room or frame_room==start_room or stop_room!=frame_room:
            return {**base,'reason':'cross_room_entry_not_verified'}
        eligible=[oid for oid in distances if target_rooms.get(oid)==frame_room]

    base.update(distance_m=min(distances.values()),distances=distances,geometric_candidates=eligible,
                path_length_m=stop.get('path_length_m'),confirmation_image_id=frame['image_id'])
    if base['contact_count']!=0:return {**base,'reason':'contact'}
    if not eligible:return {**base,'reason':'outside_target_distance' if rooms is None else 'outside_target_room'}
    if not visibility:return {**base,'reason':'pending_visibility_review','visibility_status':'pending_review'}
    if visibility.get('image_id')!=frame['image_id']:return {**base,'reason':'review_frame_mismatch'}
    verified=visibility.get('status')=='visible_correct' and visibility.get('object_id') in eligible
    if rooms is not None and verified and visibility.get('report_describes_frame') is not True:
        return {**base,'reason':'visual_report_unsubstantiated','visibility_status':visibility['status']}
    return {**base,'success':verified,'reason':'verified' if verified else 'wrong_or_unverified_target',
            'visibility_status':visibility.get('status','unverifiable')}

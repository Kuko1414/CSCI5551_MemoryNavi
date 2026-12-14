"""Shared target grounding and approach candidates; no semantic lookup or motion."""
from __future__ import annotations
import itertools,math,time
import numpy as np
from .frames import BASE_CAMERA_QUAT,BASE_CAMERA_XYZ,pose_matrix


def angle_difference(a,b):return math.atan2(math.sin(a-b),math.cos(a-b))


def point_in_polygon(point,polygon):
    x,y=point;inside=False
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        cross=(x-a[0])*(b[1]-a[1])-(y-a[1])*(b[0]-a[0])
        if abs(cross)<1e-8 and min(a[0],b[0])-1e-8<=x<=max(a[0],b[0])+1e-8 and min(a[1],b[1])-1e-8<=y<=max(a[1],b[1])+1e-8:return True
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:inside=not inside
    return inside


def footprint_free(pose,geometry):
    """Offline rectangular footprint against public boxes, not a live Nav2 proof."""
    vertices=np.asarray(geometry['footprint'],float);pad=geometry.get('footprint_padding',0.)
    hx,hy=np.max(abs(vertices),axis=0)+pad;c,s=math.cos(pose[2]),math.sin(pose[2])
    rot=np.array([[c,-s],[s,c]]);poly=np.array([[-hx,-hy],[hx,-hy],[hx,hy],[-hx,hy]])@rot.T+pose[:2]
    if not all(any(point_in_polygon(p,r['polygon']) for r in geometry['rooms']) for p in poly):return False
    for box in geometry['obstacles']:
        center=np.array([(box[0]+box[2])/2,(box[1]+box[3])/2]);ext=np.array([(box[2]-box[0])/2,(box[3]-box[1])/2])
        delta=np.asarray(pose[:2])-center
        axes=[np.array([1.,0.]),np.array([0.,1.]),rot[:,0],rot[:,1]]
        separated=any(abs(np.dot(delta,a))>hx*abs(np.dot(rot[:,0],a))+hy*abs(np.dot(rot[:,1],a))+np.dot(ext,abs(a))+1e-8 for a in axes)
        if not separated:return False
    return True


def landing_path_clear(path, goal, geometry):
    """Reserve room for the padded chassis to turn on the final approach."""
    extent = np.max(np.abs(geometry['footprint']), axis=0) + geometry['footprint_padding']
    # Half a map cell covers the gap between adjacent sampled path poses.
    radius = math.hypot(*extent) + geometry['resolution'] / math.sqrt(2)
    boxes = np.asarray(geometry['obstacles'], dtype=float).reshape(-1, 4)
    goal_xy = np.asarray(goal[:2])
    nearby = np.all((boxes[:, :2] <= goal_xy + .60 + radius)
                    & (boxes[:, 2:] >= goal_xy - .60 - radius), axis=1)
    boxes = boxes[nearby]
    for xy in np.asarray([*path, goal])[:, :2]:
        if np.linalg.norm(xy - goal_xy) > .60:
            continue
        delta = np.maximum(np.maximum(boxes[:, :2] - xy, xy - boxes[:, 2:]), 0.)
        if np.any(np.sum(delta * delta, axis=1) <= radius * radius):
            return False
    return True


def boundary_distance(xy,bounds):
    low,high=np.asarray(bounds,float)
    return float(np.linalg.norm(np.maximum(np.maximum(low[:2]-xy,np.asarray(xy)-high[:2]),0.)))


def frustum_candidate(goal,bounds,camera):
    """AABB sample visibility only; actual occlusion requires a captured image."""
    if camera is None:return {'candidate':True,'method':'not_checked'}
    low,high=np.asarray(bounds,float)
    samples=np.array(list(itertools.product([low[0],(low[0]+high[0])/2,high[0]],
                                           [low[1],(low[1]+high[1])/2,high[1]],
                                           np.linspace(low[2],high[2],5))))
    yaw=goal[2];base=pose_matrix([goal[0],goal[1],camera.get('base_z',.1)],[0,0,math.sin(yaw/2),math.cos(yaw/2)])
    transform=base@pose_matrix(BASE_CAMERA_XYZ,BASE_CAMERA_QUAT)
    optical=(np.linalg.inv(transform)@np.column_stack([samples,np.ones(len(samples))]).T).T
    k=camera['k'];positive=optical[:,2]>.03;valid=optical[positive]
    if not len(valid):return {'candidate':False,'method':'aabb_frustum_samples','visible_samples':0}
    u=k[0]*valid[:,0]/valid[:,2]+k[2];v=k[4]*valid[:,1]/valid[:,2]+k[5]
    count=int(np.count_nonzero((u>=0)&(u<camera['width'])&(v>=0)&(v<camera['height'])))
    return {'candidate':count>0,'method':'aabb_frustum_samples','visible_samples':count,'occlusion_verified':False}


def approach_candidates(target,start,standoff=.60,camera=None):
    bounds=target.get('aabb')
    if bounds is None:
        point=target.get('surface_point')
        if point is None:return []
        bounds=[point,point]
    low,high=np.asarray(bounds,float)
    if low.shape!=(3,) or high.shape!=(3,) or not np.isfinite([low,high]).all() or np.any(high<low):raise ValueError('invalid_target_geometry')
    if not .1<=standoff<=.75:raise ValueError('invalid_standoff')
    center=(low+high)/2;half=(high-low)/2;result=[];seen=set()
    aim_points=[center[:2],*list(itertools.product([low[0],high[0]],[low[1],high[1]]))]
    for distance in sorted(set([standoff,min(.70,standoff+.1)])):
        for angle in np.linspace(0,2*math.pi,24,endpoint=False):
            n=np.array([math.cos(angle),math.sin(angle)]);sign=np.where(abs(n)<1e-8,0.,np.sign(n))
            xy=center[:2]+half[:2]*sign+distance*n
            headings=[math.atan2(aim[1]-xy[1],aim[0]-xy[0]) for aim in aim_points]+[start[2]]
            for yaw in headings:
                goal=[float(xy[0]),float(xy[1]),yaw]
                key=tuple(round(x,5) for x in goal)
                if key in seen:continue
                seen.add(key);view=frustum_candidate(goal,bounds,camera)
                if not view['candidate']:continue
                result.append({'goal_pose':goal,'target_boundary_distance_m':boundary_distance(xy,bounds),
                               'visibility':view,'rank':math.dist(start[:2],xy)+.05*abs(angle_difference(yaw,start[2]))})
    return sorted(result,key=lambda r:(-r['visibility'].get('visible_samples',0),r['rank'],*r['goal_pose']))


def plan_approach(target,start,geometry,camera=None,planner=None,pose_check=None,standoff=.60,
                  max_plan_attempts=8,timeout_s=30.,backend='offline'):
    started=time.monotonic();attempts=[]
    base={'source_ref':target.get('source_ref'),'frame_id':'map','backend':backend,
          'world_sha256':geometry.get('world_sha256'),'execution_allowed':False}
    if target.get('aabb') is None and target.get('surface_point') is None:return {**base,'status':'no_geometry','reason':'target_has_no_metric_geometry'}
    distance = target.get('within_distance_m')
    if distance is not None:
        standoff = min(standoff, max(.1, distance))
    candidates=approach_candidates(target,start,standoff,camera)
    if not candidates:return {**base,'status':'no_view_candidate','reason':'no_sampled_pose_satisfies_frustum','global_impossibility_proven':False}
    if distance is not None:
        candidates = [row for row in candidates if row['target_boundary_distance_m'] <= distance]
        if not candidates:
            return {**base, 'status':'no_view_candidate', 'reason':'no_sampled_pose_within_requested_distance',
                    'global_impossibility_proven':False}
    free=pose_check or (lambda p:footprint_free(p,geometry));feasible=[]
    for row in candidates:
        if time.monotonic()-started>=timeout_s:break
        if free(row['goal_pose']):feasible.append(row)
    if not feasible:return {**base,'status':'no_free_pose','reason':'candidate_footprints_blocked','global_impossibility_proven':False}
    bounds=target.get('aabb');center=np.mean(bounds,axis=0)[:2] if bounds is not None else target['surface_point'][:2]
    target_regions=[r for r in geometry['rooms'] if point_in_polygon(center,r['polygon'])]
    feasible.sort(key=lambda r:(not any(point_in_polygon(r['goal_pose'][:2],region['polygon']) for region in target_regions),
                                -r['visibility'].get('visible_samples',0),r['rank'],*r['goal_pose']))
    if planner is None:return {**base,**feasible[0],'status':'offline_candidate','reason':'live_planning_required'}
    unique=[];extra=[];positions=set()
    for row in feasible:
        xy=tuple(round(x,4) for x in row['goal_pose'][:2])
        if xy in positions:extra.append(row)
        else:positions.add(xy);unique.append(row)
    # A pose can be collision-free at its final yaw yet leave no room for the
    # turn into it. Give the rotating padded footprint one map cell of slack
    # when another planned endpoint offers it.
    half_extents = np.max(np.abs(geometry['footprint']), axis=0) + geometry.get('footprint_padding', 0.)
    turn_radius = math.hypot(*half_extents)
    boxes = np.asarray(geometry['obstacles'], dtype=float).reshape(-1, 4)
    successes=[]
    for row in (unique+extra)[:max_plan_attempts]:
        remaining=timeout_s-(time.monotonic()-started)
        if remaining<=0:break
        response=planner(start,row['goal_pose'],remaining)
        xy = np.asarray(row['goal_pose'][:2])
        turn_margin = None
        if len(boxes):
            delta = np.maximum(np.maximum(boxes[:, :2] - xy, xy - boxes[:, 2:]), 0.)
            turn_margin = float(np.linalg.norm(delta, axis=1).min()) - turn_radius
        attempt = {'goal_pose':row['goal_pose'],'status':response['status'],'reason':response.get('reason'),
                   'turn_margin_m':turn_margin,'visible_samples':row['visibility'].get('visible_samples',0)}
        attempts.append(attempt)
        if response['status']=='succeeded' and response.get('path'):
            path=response['path'];length=sum(math.dist(a[:2],b[:2]) for a,b in zip(path,path[1:]))
            attempt['path_length_m'] = length
            successes.append({**row,'path':path,'path_length_m':length,'turn_margin_m':turn_margin})
    if successes:
        best=min(successes,key=lambda r:(r['turn_margin_m'] is not None and r['turn_margin_m'] < geometry.get('resolution',0.),
                                        -r['visibility'].get('visible_samples',0),r['path_length_m'],*r['goal_pose']))
        return {**base,**best,'status':'ready','reason':'nav2_path_found','execution_allowed':backend=='nav2',
                'attempts':attempts,'planning_wall_seconds':time.monotonic()-started}
    return {**base,'status':'no_path','reason':'sampled_candidates_exhausted_or_timeout','attempts':attempts,
            'global_impossibility_proven':False,'planning_wall_seconds':time.monotonic()-started}


def crosses_portal(path,portal):
    a,b=[np.asarray(p['position'],float) for p in portal['approach_poses']]
    normal=b-a;norm=np.linalg.norm(normal)
    if norm<1e-8:return False
    normal/=norm;tangent=np.array([-normal[1],normal[0]]);center=np.array(portal['center'])
    for p,q in zip(path,path[1:]):
        p,q=np.asarray(p[:2]),np.asarray(q[:2]);dp,dq=np.dot(p-center,normal),np.dot(q-center,normal)
        if dp*dq<=0 and abs(dp-dq)>1e-8:
            point=p+(q-p)*dp/(dp-dq)
            if abs(np.dot(point-center,tangent))<=portal['width']/2:return True
    return False

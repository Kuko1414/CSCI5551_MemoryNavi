"""Task-independent geometric catalog helpers."""
import math
import numpy as np


def room_at_pose(point, rooms):
    """Host-side point membership without an OpenCV runtime dependency."""
    x, y = point[:2]
    distances = []
    for room in rooms:
        polygon = room['polygon']
        inside_polygon, nearest = False, float('inf')
        for a, b in zip(polygon, polygon[1:] + polygon[:1]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            t = max(0., min(1., ((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy))) if dx or dy else 0.
            nearest = min(nearest, math.hypot(x-a[0]-t*dx, y-a[1]-t*dy))
            if (a[1] > y) != (b[1] > y) and x < a[0]+(y-a[1])*dx/dy:
                inside_polygon = not inside_polygon
        distances.append((0. if inside_polygon or nearest < 1e-7 else nearest, room['id']))
    best = min(distances, default=(float('inf'), None))
    return best[1] if best[0] <= .35 else None


def inside(point, polygon):
    import cv2
    return cv2.pointPolygonTest(np.asarray(polygon,np.float32),tuple(map(float,point[:2])),True)


def clearance(point, geometry):
    p=np.asarray(point[:2]);obs=np.asarray(geometry['obstacles'],float).reshape(-1,4)
    delta=np.maximum(np.maximum(obs[:,:2]-p,p-obs[:,2:]),0.)
    obstacle=float(np.linalg.norm(delta,axis=1).min()) if len(obs) else float('inf')
    region=max(inside(p,r['polygon']) for r in geometry['rooms'])
    # A shared room boundary is not an obstacle. Outer-floor containment is
    # checked separately when choosing observation positions.
    return obstacle if region>=-1e-4 else 0.


def room_for(point, rooms, bounds=None):
    import cv2
    matches=[r for r in rooms if inside(point,r['polygon'])>=0]
    if len(matches)==1:return matches[0]['id'],'center_in_polygon',False
    if bounds is not None:
        low,high=bounds;box=np.asarray([[low[0],low[1]],[high[0],low[1]],[high[0],high[1]],[low[0],high[1]]],np.float32)
        areas=[(cv2.intersectConvexConvex(box,np.asarray(r['polygon'],np.float32))[0],r['id']) for r in rooms]
        best=sorted(areas,key=lambda a:(-a[0],a[1]))[0]
        if best[0]>1e-8:return best[1],'largest_footprint_overlap',len(matches)>1
    distances=sorted([(-inside(point,r['polygon']),r['id']) for r in rooms])
    if distances[0][0]<=.35:return distances[0][1],'nearest_wall_region',True
    return None,'outside_known_regions',True


def observation_points(geometry, per_room=3):
    points=[];radius=geometry['robot_radius']
    for room in geometry['rooms']:
        x0,y0,x1,y1=room['bounds'];candidates=[]
        for y in np.arange(y0+.125,y1,.25):
            for x in np.arange(x0+.125,x1,.25):
                if inside([x,y],room['polygon'])<radius+.02:continue
                gap=clearance([x,y],geometry)
                if gap>=radius+.02:candidates.append((gap,float(x),float(y)))
        chosen=[]
        while candidates and len(chosen)<per_room:
            if not chosen:key=lambda c:(c[0],-c[2],-c[1])
            else:key=lambda c:(min(math.hypot(c[1]-p[0],c[2]-p[1]) for p in chosen),c[0],-c[2],-c[1])
            best=max(candidates,key=key);xy=[best[1],best[2]]
            if chosen and min(math.dist(xy,p) for p in chosen)<1.:break
            chosen.append(xy);candidates.remove(best)
            points.append(dict(id=f'w{len(points):04d}',room_id=room['id'],position=xy,
                               clearance_m=best[0],method='task_independent_clearance_grid_0.25m'))
    return points


def segment_free(a,b,geometry):
    return all(clearance(p,geometry)>=geometry['robot_radius'] for p in np.linspace(a,b,max(2,int(math.dist(a,b)/.05)+1)))


def open_connections(geometry, existing):
    """Only publish an unlabeled opening where a full body-width strip is free."""
    rooms=geometry['rooms'];found=[];radius=geometry['robot_radius']
    for i,a in enumerate(rooms):
        for b in rooms[i+1:]:
            if any(set(e['rooms'])=={a['id'],b['id']} for e in existing):continue
            for axis in (0,1):
                other=1-axis;ab,bb=a['bounds'],b['bounds']
                pairs=[(ab[axis+2],bb[axis]),(bb[axis+2],ab[axis])]
                left,right=min(pairs,key=lambda p:abs(p[1]-p[0]))
                if abs(right-left)>.5:continue
                lo=max(ab[other],bb[other]);hi=min(ab[other+2],bb[other+2]);runs=[];run=[]
                for value in np.arange(lo,hi,.05):
                    p=np.zeros(2);p[axis]=(left+right)/2;p[other]=value
                    n=np.eye(2)[axis];ends=[p-.6*n,p+.6*n]
                    memberships=[room_for(x,rooms)[0] for x in ends]
                    valid=set(memberships)=={a['id'],b['id']} and segment_free(*ends,geometry)
                    if valid:run.append(p)
                    elif run:runs.append(run);run=[]
                if run:runs.append(run)
                if not runs:continue
                largest=max(runs,key=len)
                # Centers were already checked with the full body radius.
                # Requiring another body diameter here would inflate twice.
                if len(largest)<2:continue
                center=largest[len(largest)//2];n=np.eye(2)[axis]
                poses=[]
                for sign in (-1,1):
                    p=center+sign*.6*n;rid=room_for(p,rooms)[0]
                    poses.append(dict(room_id=rid,position=p.tolist(),yaw=math.atan2(-sign*n[1],-sign*n[0])))
                found.append(dict(id=f'p_open_{a["id"]}_{b["id"]}',rooms=[a['id'],b['id']],
                    center=center.tolist(),width=min(hi-lo,(len(largest)-1)*.05+2*radius),approach_poses=poses,
                    status='map_opening_candidate',traversability={'status':'geometry_checked','live_verified':False},
                    direction='bidirectional',source='public_occupancy_strip'))
                break
    return found

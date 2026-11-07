"""Label-free map geometry, generic observation points and depth grounding."""
from __future__ import annotations
import heapq,json,math
from pathlib import Path
import numpy as np


def filter_scan(ranges):
    """Circular 3-ray median removes isolated depth-edge spikes; retain raw scan."""
    values=np.asarray(ranges,dtype=float)
    values=np.where(np.isfinite(values)&(values>=.05),values,np.inf)
    return np.median(np.stack([np.roll(values,1),values,np.roll(values,-1)]),axis=0).tolist()


def bbox_from_1000(values):
    """The public VLM protocol uses explicit 0..1000 normalized coordinates."""
    if not isinstance(values,list) or len(values)!=4:
        raise ValueError('bbox_requires_four_0_to_1000_coordinates')
    if not all(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1000 for v in values):
        raise ValueError('bbox_coordinates_must_be_0_to_1000')
    if values[2]-values[0]<10 or values[3]-values[1]<10:
        raise ValueError('bbox_too_small_use_0_to_1000_not_0_to_1')
    return [float(v)/1000 for v in values]


def contains(x,y,b,margin=0.):
    return b[0]-margin<=x<=b[2]+margin and b[1]-margin<=y<=b[3]+margin


class Geometry:
    def __init__(self,path):
        self.data=json.loads(Path(path).read_text());self.bounds=self.data['bounds']
        self.radius=self.data['robot_radius'];self.resolution=.15

    def room(self,x,y):
        return next((r['id'] for r in self.data['rooms'] if contains(x,y,r['bounds'])),'unknown')

    def free(self,x,y,margin=None):
        margin=self.radius if margin is None else margin
        if not any(contains(x,y,r['bounds']) for r in self.data['rooms']):return False
        return not any(contains(x,y,b,margin) for b in self.data['obstacles'])

    def path_length(self,start,end):
        """A small deterministic occupancy-grid reachability check, not a policy."""
        if not self.free(*end[:2]):return math.inf
        res=self.resolution;ox,oy=self.bounds[:2]
        cell=lambda p:(round((p[0]-ox)/res),round((p[1]-oy)/res))
        point=lambda c:(ox+c[0]*res,oy+c[1]*res)
        a,b=cell(start),cell(end);queue=[(0.,0.,a)];cost={a:0.}
        free_cache={}
        def free(c):
            if c not in free_cache:free_cache[c]=self.free(*point(c))
            return free_cache[c]
        while queue:
            _,g,u=heapq.heappop(queue)
            if g>cost.get(u,math.inf):continue
            if u==b:return g*res
            for dx,dy in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]:
                v=(u[0]+dx,u[1]+dy)
                if not free(v) or (dx and dy and (not free((u[0]+dx,u[1])) or not free((u[0],u[1]+dy)))):continue
                ng=g+math.hypot(dx,dy)
                if ng<cost.get(v,math.inf):
                    cost[v]=ng;heapq.heappush(queue,(ng+math.dist(v,b),ng,v))
        return math.inf

    def approach(self,xy,start,size=None):
        """Generate standoff candidates from geometry; never use task answer routes."""
        sx,sy=(size or [0.,0.])[:2];candidates=[]
        for angle in [i*math.pi/8 for i in range(16)]:
            nx,ny=math.cos(angle),math.sin(angle)
            # Sample the rectangle's Minkowski boundary, not a circumscribed circle.
            # A max(size) circle leaves the short face of a sofa/TV too far away.
            bx=math.copysign(sx/2,nx) if abs(nx)>1e-6 else 0.
            by=math.copysign(sy/2,ny) if abs(ny)>1e-6 else 0.
            x,y=xy[0]+bx+.55*nx,xy[1]+by+.55*ny
            if not self.free(x,y):continue
            length=self.path_length(start,[x,y])
            if math.isfinite(length):candidates.append((length,[x,y,math.atan2(xy[1]-y,xy[0]-x)]))
        if not candidates:raise ValueError('no_reachable_approach')
        return min(candidates,key=lambda v:v[0])[1]

    def candidates(self,visited=()):
        return [p for p in self.data['waypoints'] if p['id'] not in visited]


def ground_region(bbox,depth,k,pose,camera_translation=(.12,0,.5)):
    """Project a normalized image box via aligned forward depth into map XY.

    Camera optical coordinates are right/down/forward; robot is forward/left/up.
    The runtime binds RGB, depth and pose to one observation before this call.
    """
    if len(bbox)!=4 or not all(math.isfinite(float(v)) and 0<=v<=1 for v in bbox):raise ValueError('invalid_bbox')
    x0,y0,x1,y1=map(float,bbox)
    if x1-x0<.01 or y1-y0<.01:raise ValueError('bbox_too_small')
    h,w=depth.shape;u=(x0+x1)/2*w;v=(y0+y1)/2*h
    xa,xb=int((x0*.25+x1*.75)*w),int((x0*.75+x1*.25)*w)
    ya,yb=int((y0*.25+y1*.75)*h),int((y0*.75+y1*.25)*h)
    patch=depth[max(0,yb):min(h,ya+1),max(0,xb):min(w,xa+1)]
    valid=patch[np.isfinite(patch)&(patch>.08)&(patch<9.5)]
    if valid.size<8 or valid.size/max(1,patch.size)<.25:raise ValueError('depth_unavailable')
    z=float(np.median(valid));right=(u-k[2])*z/k[0];down=(v-k[5])*z/k[4]
    forward=z+camera_translation[0];left=-right+camera_translation[1]
    x,y,yaw=pose
    return [x+math.cos(yaw)*forward-math.sin(yaw)*left,
            y+math.sin(yaw)*forward+math.cos(yaw)*left,
            .10+camera_translation[2]-down]


def boundary_distance(xy,obj):
    x,y=obj['position'][:2];sx,sy=obj['size'][:2]
    return math.hypot(max(abs(xy[0]-x)-sx/2,0),max(abs(xy[1]-y)-sy/2,0))

"""Export a label-free Nav2 grid from actual Webots collision geometry."""
import json
import math
from pathlib import Path

import cv2
import numpy as np


def field(node, name):
    return node.getBaseNodeField(name) if node.isProto() else node.getField(name)


def local_transform(node):
    result = np.eye(4)
    f = field(node, 'translation')
    if f: result[:3, 3] = f.getSFVec3f()
    f = field(node, 'rotation')
    if f:
        axis = np.array(f.getSFRotation()[:3],dtype=float)
        angle = f.getSFRotation()[3]
        norm = np.linalg.norm(axis)
        if norm:
            x,y,z = axis/norm
            cross = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            result[:3,:3] = np.eye(3)+math.sin(angle)*cross+(1-math.cos(angle))*(cross@cross)
    f = field(node, 'scale')
    if f: result[:3,:3] = result[:3,:3] @ np.diag(f.getSFVec3f())
    return result


def geometry_vertices(node):
    kind = node.getBaseTypeName()
    if kind == 'Box':
        x,y,z = np.array(field(node,'size').getSFVec3f())/2
        return np.array([[a,b,c] for a in (-x,x) for b in (-y,y) for c in (-z,z)])
    if kind in ('Cylinder','Capsule','Sphere'):
        radius = field(node,'radius').getSFFloat()
        height = field(node,'height').getSFFloat() if kind != 'Sphere' else 0.
        half = height/2+(radius if kind in ('Capsule','Sphere') else 0.)
        return np.array([[radius*math.cos(a),radius*math.sin(a),z]
                         for a in np.linspace(0,2*math.pi,24,endpoint=False) for z in (-half,half)])
    if kind == 'Plane':
        x,y = np.array(field(node,'size').getSFVec2f())/2
        return np.array([[-x,-y,0],[x,-y,0],[x,y,0],[-x,y,0]])
    if kind in ('IndexedFaceSet','IndexedLineSet'):
        coord = field(node,'coord').getSFNode()
        points = field(coord,'point')
        return np.array([points.getMFVec3f(i) for i in range(points.getCount())])
    return None


def export_collision_map(robot, root, scene):
    """Project collision hulls intersecting the robot's vertical body envelope."""
    root = Path(root)
    shapes, unsupported = [], []
    floor_regions = scene['rooms']
    z_min,z_max = scene['geometry_height_band_m']

    def bounds(node, transform):
        if node is None: return
        kind = node.getBaseTypeName()
        if kind in ('Pose','Transform','Solid'):
            transform = transform @ local_transform(node)
        if kind == 'Shape':
            bounds(field(node,'geometry').getSFNode(), transform)
            return
        children = field(node,'children')
        if children:
            for i in range(children.getCount()): bounds(children.getMFNode(i),transform)
            return
        vertices = geometry_vertices(node)
        if vertices is None:
            unsupported.append(kind)
            return
        if not len(vertices): return
        vertices = vertices @ transform[:3,:3].T + transform[:3,3]
        if vertices[:,2].max() <= z_min or vertices[:,2].min() >= z_max: return
        hull = cv2.convexHull(vertices[:,:2].astype(np.float32)).reshape(-1,2)
        shapes.append(hull)

    def walk(node, transform):
        if node is None: return
        kind = node.getBaseTypeName()
        if kind == 'Robot': return
        # Internal PROTO nodes expose fields, but do not support getId/getPose.
        if kind in ('Pose','Transform','Solid'):
            transform = transform @ local_transform(node)
        if kind == 'Solid':
            bounding = field(node,'boundingObject')
            if bounding:
                bounds(bounding.getSFNode(),transform)
        children = field(node,'children')
        if children:
            for i in range(children.getCount()): walk(children.getMFNode(i),transform)
        endpoint = field(node,'endPoint')
        if endpoint: walk(endpoint.getSFNode(),transform)

    walk(robot.getRoot(),np.eye(4))
    floor_xy = np.array([p for r in floor_regions for p in r['polygon']])
    resolution = scene['resolution']
    origin = np.floor((floor_xy.min(axis=0)-.5)/resolution)*resolution
    high = np.ceil((floor_xy.max(axis=0)+.5)/resolution)*resolution
    width,height = np.rint((high-origin)/resolution).astype(int)
    pixels = np.zeros((height,width),dtype=np.uint8)
    cells = lambda xy: np.rint((np.asarray(xy)-origin)/resolution).astype(np.int32)
    for region in floor_regions: cv2.fillPoly(pixels,[cells(region['polygon'])],254)
    for hull in shapes: cv2.fillPoly(pixels,[cells(hull)],0)
    folder = root/'assets/maps'
    folder.mkdir(exist_ok=True,parents=True)
    stem = folder/scene['id']
    stem.with_suffix('.pgm').write_bytes(f'P5\n{width} {height}\n255\n'.encode()+np.flipud(pixels).tobytes())
    stem.with_suffix('.yaml').write_text(f'image: {scene["id"]}.pgm\nmode: trinary\nresolution: {resolution}\norigin: [{origin[0]}, {origin[1]}, 0.0]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    result = dict(schema_version=1, layout_id=scene['id'], world_sha256=scene['world_sha256'],
                  source='Webots expanded collision boundingObjects', resolution=resolution,
                  bounds=[*origin.tolist(),*high.tolist()], robot_radius=scene['robot_radius'],
                  geometry_height_band_m=[z_min,z_max], collision_shapes=len(shapes),
                  unsupported_bounding_types=sorted(set(unsupported)),
                  rooms=[dict(id=r['id'],bounds=r['bounds']) for r in floor_regions],
                  obstacles=[[float(h[:,0].min()),float(h[:,1].min()),float(h[:,0].max()),float(h[:,1].max())] for h in shapes],
                  portals=[],waypoints=[], occupancy_pixels=int(np.count_nonzero(pixels==0)),
                  free_pixels=int(np.count_nonzero(pixels==254)))
    stem.with_suffix('.geometry.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

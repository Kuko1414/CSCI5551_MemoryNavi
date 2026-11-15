"""Read-only export of the frozen world; never worldSave or edit scene objects."""
import hashlib,json,math,os,re
from pathlib import Path

import cv2
import numpy as np
import yaml

from .world_map import field,local_transform,geometry_vertices
from spatial_memory.frames import json_bytes,sha256
from spatial_memory.geometry import room_for,observation_points,open_connections,segment_free

ROOM_LABELS={
 'LIVING_ROOM_1':('living room',['客厅','起居室']), 'LIVING_ROOM_2':('living room 2',['客厅2','起居区2']),
 'GARDEN':('garden',['花园']), 'KITCHEN':('kitchen',['厨房']), 'CORRIDOR':('corridor',['走廊']),
 'BATHROOM_1':('bathroom',['浴室','卫生间']), 'ROOM_1':('west bedroom',['西侧卧室','卧室1']),
 'ROOM_2':('east bedroom',['东侧卧室','卧室2'])}
ALIASES={
 'Fridge':['refrigerator','冰箱'], 'Bed':['床'], 'Sofa':['couch','多人长沙发'],
 'Armchair':['single armchair','单人扶手椅'], 'Chair':['椅子'], 'WoodenChair':['wooden chair','木椅'],
 'Table':['桌子'], 'RoundTable':['round table','圆桌'], 'Desk':['书桌'], 'Cabinet':['柜子'],
 'Television':['TV','电视','电视机'], 'Laptop':['laptop computer','笔记本电脑'],
 'Monitor':['computer monitor','显示器'], 'DesktopComputer':['台式电脑'], 'Keyboard':['键盘'],
 'ComputerMouse':['鼠标'], 'PottedTree':['potted plant','盆栽'], 'Book':['书'], 'Plate':['盘子'],
 'Glass':['drinking glass','玻璃杯'], 'Wineglass':['wine glass','酒杯'], 'Carafe':['水壶'],
 'WaterBottle':['水瓶'], 'BeerBottle':['啤酒瓶'], 'BiscuitBox':['饼干盒'], 'CerealBox':['麦片盒'],
 'Apple':['苹果'], 'Orange':['橙子'], 'FruitBowl':['果盘'], 'Fork':['叉子'], 'Knife':['刀'],
 'WoodenSpoon':['木勺'], 'Cookware':['锅具'], 'Lid':['锅盖'], 'WashingMachine':['洗衣机'],
 'BathroomSink':['洗手盆'], 'Bathtube':['bathtub','浴缸'], 'Toilet':['马桶'], 'Radiator':['暖气片'],
 'Barbecue':['grill','烧烤架'], 'CardboardBox':['纸箱'], 'Clock':['时钟'], 'FloorLight':['落地灯'],
 'Window':['窗户'], 'Carpet':['地毯'], 'FireExtinguisher':['灭火器'], 'OfficeTelephone':['电话']}
EXCLUDED={'Wall','SolidBox','TexturedBackground','TexturedBackgroundLight'}


def declared_children(node):
    f=node.getField('children')
    if f:
        for i in range(f.getCount()):yield i,f.getMFNode(i)


def local_vertices(node,matrix=None,unsupported=None):
    if node is None:return np.empty((0,3))
    matrix=np.eye(4) if matrix is None else matrix;unsupported=[] if unsupported is None else unsupported
    kind=node.getBaseTypeName()
    if kind in ('Pose','Transform','Solid','Robot'):matrix=matrix@local_transform(node)
    if kind=='Shape':return local_vertices(field(node,'geometry').getSFNode(),matrix,unsupported)
    f=field(node,'children')
    if f:
        rows=[local_vertices(f.getMFNode(i),matrix,unsupported) for i in range(f.getCount())]
        return np.concatenate([r for r in rows if len(r)]) if any(len(r) for r in rows) else np.empty((0,3))
    vertices=geometry_vertices(node)
    if vertices is None:
        unsupported.append(kind);return np.empty((0,3))
    return vertices@matrix[:3,:3].T+matrix[:3,3]


def quaternion(matrix):
    # Robust conversion for rotations near pi, without a scipy dependency.
    r=np.asarray(matrix)[:3,:3];values,vectors=np.linalg.eigh(np.array([
        [r[0,0]-r[1,1]-r[2,2],r[1,0]+r[0,1],r[2,0]+r[0,2],r[2,1]-r[1,2]],
        [r[1,0]+r[0,1],r[1,1]-r[0,0]-r[2,2],r[2,1]+r[1,2],r[0,2]-r[2,0]],
        [r[2,0]+r[0,2],r[2,1]+r[1,2],r[2,2]-r[0,0]-r[1,1],r[1,0]-r[0,1]],
        [r[2,1]-r[1,2],r[0,2]-r[2,0],r[1,0]-r[0,1],np.trace(r)]]))
    q=vectors[:,np.argmax(values)];q=q if q[3]>=0 else -q
    return q.tolist()


def object_collision_vertices(node):
    """Collect compound Solid/Joint colliders in the semantic object's frame."""
    parts=[];unsupported=[]
    def visit(current,matrix,is_root=False):
        if current is None:return
        kind=current.getBaseTypeName()
        if not is_root and kind in ('Solid','Robot','Pose','Transform'):matrix=matrix@local_transform(current)
        if kind in ('Solid','Robot'):
            f=field(current,'boundingObject')
            if f:
                vertices=local_vertices(f.getSFNode(),matrix,unsupported)
                if len(vertices):parts.append(vertices)
        children=field(current,'children')
        if children:
            for i in range(children.getCount()):visit(children.getMFNode(i),matrix)
        endpoint=field(current,'endPoint')
        if endpoint:visit(endpoint.getSFNode(),matrix)
    visit(node,np.eye(4),True)
    return (np.concatenate(parts) if parts else np.empty((0,3))),unsupported



def make_relation_candidates(objects):
    relation_candidates=[]
    for i,a in enumerate(objects):
        if a['room_id'] is None or a['geometry']['aabb'] is None:continue
        alo,ahi=np.asarray(a['geometry']['aabb'])
        for b in objects[i+1:]:
            if b['room_id']!=a['room_id'] or b['geometry']['aabb'] is None:continue
            blo,bhi=np.asarray(b['geometry']['aabb'])
            gap=float(np.linalg.norm(np.maximum(np.maximum(alo[:2]-bhi[:2],blo[:2]-ahi[:2]),0.)))
            if gap<=.5:
                relation_candidates.append(dict(subject=a['id'],relation='near',object_id=b['id'],
                    horizontal_boundary_gap_m=gap,status='unverified_geometric_candidate'))
            for top,bottom,tlo,thi,slo,shi in [(a,b,alo,ahi,blo,bhi),(b,a,blo,bhi,alo,ahi)]:
                area=float(np.prod(np.maximum(thi[:2]-tlo[:2],0.)))
                overlap=float(np.prod(np.maximum(np.minimum(thi[:2],shi[:2])-np.maximum(tlo[:2],slo[:2]),0.)))
                if area>1e-8 and overlap/area>=.5 and abs(float(tlo[2]-shi[2]))<=.03:
                    relation_candidates.append(dict(subject=top['id'],relation='on',object_id=bottom['id'],
                        vertical_gap_m=float(tlo[2]-shi[2]),overlap_ratio=overlap/area,status='unverified_geometric_candidate'))
    return relation_candidates

def export_scene(robot,root):
    root=Path(root);layout='complete_apartment';world=root/'assets/worlds'/f'{layout}.wbt'
    old=json.loads((root/'assets/maps'/f'{layout}.geometry.json').read_text())
    nav=yaml.safe_load((root/'configs/nav2.yaml').read_text())
    params=nav['local_costmap']['local_costmap']['ros__parameters']
    footprint=json.loads(params['footprint']);padding=float(params.get('footprint_padding',.01))
    rooms=[];semantic_rooms={};source_rooms={}
    floor=robot.getFromDef('FLOOR')
    for i,node in declared_children(floor):
        pose=np.asarray(node.getPose()).reshape(4,4);vertices=local_vertices(node)
        # local_vertices includes the floor child's own transform; use only its children here.
        parts=[local_vertices(c) for _,c in declared_children(node)]
        vertices=np.concatenate([p for p in parts if len(p)])
        vertices=vertices@pose[:3,:3].T+pose[:3,3]
        poly=cv2.convexHull(vertices[:,:2].astype(np.float32)).reshape(-1,2).astype(float).tolist()
        rid=f'r{i}';bounds=[min(p[0] for p in poly),min(p[1] for p in poly),max(p[0] for p in poly),max(p[1] for p in poly)]
        rooms.append(dict(id=rid,polygon=poly,bounds=bounds))
        name=node.getDef();label,aliases=ROOM_LABELS.get(name,(name.casefold(),[]));source_rooms[rid]=name
        semantic_rooms[rid]=dict(schema_version=2,record_type='room',room_id=rid,label=label,aliases=aliases,
            bounds=bounds,polygon=poly,objects=[],evidence_ids=[],evidence_status='not_captured',
            source='frozen_simulator_scene',timestamp={'simulation_seconds':robot.getTime()})
    geometry=dict(schema_version=2,record_type='public_geometry',layout_id=layout,frame_id='map',
        world_sha256=sha256(world),map_sha256=sha256(root/'assets/maps'/f'{layout}.pgm'),
        bounds=old['bounds'],resolution=old['resolution'],robot_radius=max(math.hypot(*v) for v in footprint)+padding,
        footprint=footprint,footprint_padding=padding,rooms=rooms,obstacles=old['obstacles'],portals=[],waypoints=[])
    geometry['waypoints']=observation_points(geometry)
    entries=[];doors=[];excluded=[]
    def walk(node,path):
        kind=node.getTypeName()
        if node.getDef() in ('FLOOR','ROBOT'):
            excluded.append(dict(path=path,type=kind,reason='floor_or_robot'));return
        if node.isProto():
            if kind in EXCLUDED:excluded.append(dict(path=path,type=kind,reason='structural_or_rendering'));return
            if node.getBaseTypeName() not in ('Solid','Robot','Pose','Transform','Group'):
                excluded.append(dict(path=path,type=kind,reason='non_object_node'));return
            if kind=='Door':doors.append((node,path));return
            entries.append((node,path));return
        for i,child in declared_children(node):walk(child,f'{path}/children[{i}]')
    walk(robot.getRoot(),'root')
    objects=[];registry=[];unassigned=[]
    from controller import Field
    for i,(node,path) in enumerate(entries):
        kind=node.getTypeName();oid='o'+hashlib.sha256((layout+':'+path+':'+kind).encode()).hexdigest()[:12]
        pose=np.asarray(node.getPose()).reshape(4,4)
        vertices,unsupported=object_collision_vertices(node)
        if len(vertices):
            vertices=vertices@pose[:3,:3].T+pose[:3,3];low,high=vertices.min(axis=0),vertices.max(axis=0)
            bounds=[low.tolist(),high.tolist()];position=((low+high)/2).tolist();size=(high-low).tolist()
            poly=cv2.convexHull(vertices[:,:2].astype(np.float32)).reshape(-1,2).astype(float).tolist()
        else:bounds=None;position=pose[:3,3].tolist();size=None;poly=None
        rid,method,review=room_for(position,rooms,bounds)
        label=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',kind).lower()
        attributes={};color=node.getField('color')
        if color and color.getType()==Field.SF_COLOR:attributes['color_rgb']=color.getSFColor()
        name=field(node,'name');name=name.getSFString() if name else ''
        obj=dict(schema_version=2,record_type='object',id=oid,room_id=rid,label=label,
            aliases=ALIASES.get(kind,[]),position=position,size=size,frame_id='map',
            position_reference='collision_aabb_center' if bounds else 'model_origin_geometry_unavailable',
            source_pose={'position':pose[:3,3].tolist(),'orientation_xyzw':quaternion(pose)},
            geometry={'aabb':bounds,'footprint':poly,'status':'available' if bounds else 'unavailable',
                      'unsupported_types':sorted(set(unsupported))},attributes=attributes,relations=[],
            room_assignment={'method':method,'review_required':review},evidence_ids=[],evidence_status='not_captured',
            source={'method':'simulator_declared_object','source_key':path,'proto_type':kind,'node_name':name},
            timestamp={'simulation_seconds':robot.getTime()})
        registry.append(dict(id=oid,source_key=path,proto_type=kind,node_name=name));objects.append(obj)
        if rid is None:unassigned.append(obj)
        else:semantic_rooms[rid]['objects'].append(obj)
    edges=[];door_inventory=[]
    for i,(node,path) in enumerate(doors):
        pose=np.asarray(node.getPose()).reshape(4,4);center=pose[:2,3];normal=pose[:2,0];normal/=np.linalg.norm(normal)
        size=node.getField('size').getSFVec3f();frame=node.getField('frameSize').getSFVec3f()
        ends=[center-.6*normal,center+.6*normal];rids=[room_for(p,rooms)[0] for p in ends]
        angle=node.getField('position').getSFFloat();entry=dict(source_key=path,center=center.tolist(),candidate_rooms=rids,door_angle_rad=angle)
        if None in rids or rids[0]==rids[1]:entry['status']='outside_or_same_region';door_inventory.append(entry);continue
        free=segment_free(*ends,geometry);pid=f'p{i:04d}'
        edge=dict(id=pid,rooms=rids,center=center.tolist(),width=size[1]-2*frame[1],
            approach_poses=[dict(room_id=rid,position=p.tolist(),yaw=math.atan2(center[1]-p[1],center[0]-p[0])) for rid,p in zip(rids,ends)],
            status='open' if abs(angle)>.5 else 'closed',door_angle_rad=angle,direction='bidirectional',
            traversability={'status':'geometry_checked' if free else 'needs_review','live_verified':False},source='declared_door_geometry')
        edges.append(edge);entry.update(id=pid,status='connection');door_inventory.append(entry)
    edges+=open_connections(geometry,edges);geometry['portals']=edges
    relation_candidates=make_relation_candidates(objects)
    baseline=dict(schema_version=2,layout_id=layout,world_sha256=sha256(world),map_sha256=geometry['map_sha256'],
        map_yaml_sha256=sha256(root/'assets/maps'/f'{layout}.yaml'),nav2_sha256=sha256(root/'configs/nav2.yaml'),
        native_nav2_generator_sha256=sha256(root/'scripts/configure_native_nav2.py'),frame_id='map',
        position_unit='m',angle_unit='rad',quaternion_order='xyzw',robot_footprint=footprint,
        footprint_padding=padding,source_commit=os.getenv('ROOM_MEMORY_SOURCE_COMMIT'),
        exporter_sha256=sha256(Path(__file__).resolve()))
    baseline['scene_state_sha256']=hashlib.sha256(json_bytes({o['id']:o['source_pose'] for o in objects})).hexdigest()
    records={'geometry.json':geometry,'topology.json':dict(schema_version=2,layout_id=layout,edges=edges),
        'registry.json':dict(schema_version=2,source_rooms=source_rooms,objects=registry,doors=door_inventory,excluded=excluded),
        'baseline.json':baseline,'evidence.json':dict(schema_version=2,records={}),
        'relation_candidates.json':dict(schema_version=2,records=relation_candidates),
        'unassigned.json':dict(schema_version=2,objects=unassigned)}
    records.update({f'rooms/{rid}.json':room for rid,room in semantic_rooms.items()})
    return records,objects

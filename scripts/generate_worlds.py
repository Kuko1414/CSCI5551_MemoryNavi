#!/usr/bin/env python3
"""Generate self-contained Webots worlds, occupancy maps and ideal memory.

The scene specifications are construction inputs, never an online policy input.
Public geometry has opaque IDs and no object labels. Task answers live separately.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'ros2_ws/src/room_memory'))
from room_memory.snapshot import publish_snapshot
from room_memory.memory import MemoryStore


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def room(rid, label, box):
    return dict(id=rid, label=label, bounds=box)


def obj(oid, rid, label, xy, size, color, aliases=(), attributes=None):
    return dict(id=oid, room_id=rid, label=label, aliases=list(aliases),
                position=[*xy, size[2] / 2], size=size, color=color,
                attributes=attributes or {}, relations=[])


def wall(x, y, sx, sy):
    return dict(position=[x, y, 1.1], size=[sx, sy, 2.2])


def split_wall(axis, fixed, lo, hi, door, width=1.3):
    pieces = []
    for a, b in [(lo, door-width/2), (door+width/2, hi)]:
        if b > a:
            pieces.append(wall(fixed, (a+b)/2, .12, b-a) if axis == 'x'
                          else wall((a+b)/2, fixed, b-a, .12))
    return pieces


def scenes():
    blue, red, wood = [.12,.32,.7], [.72,.12,.12], [.42,.24,.10]
    a = dict(id='layout_a', bounds=[-.5,-.5,12.5,4.5], start=[1,2,0],
             rooms=[room('r0','living room',[0,0,4,4]),
                    room('r1','office',[4,0,8,4]), room('r2','kitchen',[8,0,12,4])],
             walls=[wall(6,0,12,.12),wall(6,4,12,.12),wall(0,2,.12,4),wall(12,2,.12,4)]
                   +split_wall('x',4,0,4,2)+split_wall('x',8,0,4,2),
             portals=[dict(id='d0',rooms=['r0','r1'],center=[4,2],width=1.3),
                      dict(id='d1',rooms=['r1','r2'],center=[8,2],width=1.3)],
             objects=[obj('o01','r0','sofa',[1.3,3.3],[1.5,.65,.8],blue,['couch'],{'color':'blue'}),
                      obj('o02','r0','plant',[3.1,3.2],[.45,.45,1.0],[.15,.5,.15],['potted plant']),
                      obj('o03','r0','television',[.55,.8],[.25,1.1,1.0],[.05,.05,.05],['TV']),
                      obj('o04','r1','table',[6.2,3.2],[1.3,.7,.75],wood,['desk']),
                      obj('o05','r1','chair',[5.2,.7],[.55,.55,.85],red,[],{'color':'red'}),
                      obj('o06','r1','cabinet',[7.4,3.35],[.65,.5,1.2],wood,['cupboard']),
                      obj('o07','r1','microwave',[7.2,.7],[.65,.45,.45],[.6,.6,.6],['microwave oven']),
                      obj('o08','r2','refrigerator',[11.4,3.1],[.75,.75,1.7],[.9,.9,.9],['fridge']),
                      obj('o09','r2','table',[10.2,.65],[1.2,.65,.75],wood,['dining table']),
                      obj('o10','r2','chair',[9.1,3.2],[.55,.55,.85],blue,[],{'color':'blue'})])
    # Floor bounds derived from MemoryNavi complete_apartment_exploration.wbt.
    # Door apertures are widened and furniture simplified for this course variant.
    b = dict(id='layout_b', bounds=[-10.5,-13.7,.5,.5], start=[-8,-4,0],
             rooms=[room('r0','living room',[-10,-6.45,-3.74,-.15]),
                    room('r1','kitchen',[-3.74,-6.45,-.14,-.15]),
                    room('r2','bedroom',[-9.85,-13.2,-5.55,-8.58]),
                    room('r3','corridor',[-10,-8.58,-.14,-6.45])],
             walls=[wall(-5.07,-.15,9.86,.12),wall(-10,-4.365,.12,8.43),
                    wall(-.14,-4.365,.12,8.43),wall(-3.74,-3.3,.12,6.3),
                    wall(-9.85,-10.89,.12,4.62),wall(-5.55,-10.89,.12,4.62),
                    wall(-7.7,-13.2,4.3,.12)]
                   +split_wall('y',-6.45,-10,-3.74,-7)
                   +split_wall('y',-6.45,-3.74,-.14,-1.9)
                   +split_wall('y',-8.58,-10,-.14,-7.7),
             portals=[dict(id='d0',rooms=['r0','r3'],center=[-7,-6.45],width=1.3),
                      dict(id='d1',rooms=['r1','r3'],center=[-1.9,-6.45],width=1.3),
                      dict(id='d2',rooms=['r2','r3'],center=[-7.7,-8.58],width=1.3)],
             objects=[obj('o01','r0','sofa',[-8.2,-1.1],[1.6,.7,.8],blue,['couch'],{'color':'blue'}),
                      obj('o02','r0','plant',[-4.6,-1],[.45,.45,1.0],[.15,.5,.15]),
                      obj('o03','r0','television',[-9.3,-4.6],[.25,1.1,1.0],[.05,.05,.05],['TV']),
                      obj('o04','r1','refrigerator',[-.8,-1.1],[.75,.75,1.7],[.9,.9,.9],['fridge']),
                      obj('o05','r1','table',[-2.6,-2.7],[1.2,.65,.75],wood,['dining table']),
                      obj('o06','r1','chair',[-.9,-4.8],[.55,.55,.85],red,[],{'color':'red'}),
                      obj('o07','r2','bed',[-8.7,-11.8],[1.25,1.9,.6],[.25,.5,.75]),
                      obj('o08','r2','cabinet',[-6.2,-12.6],[.65,.5,1.2],wood,['cupboard']),
                      obj('o09','r2','chair',[-6.2,-9.5],[.55,.55,.85],blue,[],{'color':'blue'}),
                      obj('o10','r0','microwave',[-4.4,-4.8],[.65,.45,.45],[.6,.6,.6],['microwave oven'])])
    for s in (a,b):
        s['objects'][5 if s is a else 7]['relations'] = []
        s.update(schema_version=1, resolution=.05, robot_radius=.24,
                 camera=dict(width=640,height=480,fov=1.4,translation=[.12,0,.5]))
    a['objects'][5]['relations']=[dict(relation='near',object_id='o04')]
    return [a,b]


def box_shape(position, size, color):
    p=' '.join(map(str,position)); z=' '.join(map(str,size)); c=' '.join(map(str,color))
    return f'Pose {{ translation {p} children [ Shape {{ appearance PBRAppearance {{ baseColor {c} roughness 0.8 metalness 0 }} geometry Box {{ size {z} }} }} ] }}'


def furniture(o, index):
    x,y,z=o['position']; sx,sy,sz=o['size']; color=o['color']; label=o['label']
    shapes=[]
    if label in ('chair','table'):
        top=.43 if label=='chair' else sz-.06
        shapes.append(box_shape([0,0,top-sz/2],[sx,sy,.09],color))
        for dx in (-sx/2+.07,sx/2-.07):
            for dy in (-sy/2+.07,sy/2-.07):
                shapes.append(box_shape([dx,dy,top/2-sz/2],[.07,.07,top],[.2,.2,.2]))
        if label=='chair': shapes.append(box_shape([0,sy/2-.05,.67-sz/2],[sx,.08,.36],color))
    elif label=='sofa':
        shapes=[box_shape([0,0,-sz*.12],[sx,sy,sz*.65],color),
                box_shape([0,sy*.40,sz*.17],[sx,sy*.20,sz*.65],color)]
        for dx in (-sx*.45,sx*.45): shapes.append(box_shape([dx,0,.05],[sx*.1,sy,sz*.7],color))
    elif label=='plant':
        shapes=[box_shape([0,0,-sz*.3],[sx*.7,sy*.7,sz*.4],[.5,.25,.12])]
        shapes.append(f'Transform {{ translation 0 0 {sz*.15} scale 1 1 1.8 children [ Shape {{ appearance PBRAppearance {{ baseColor 0.1 0.5 0.12 roughness 1 metalness 0 }} geometry Sphere {{ radius {sx*.48} subdivision 2 }} }} ] }}')
    else:
        shapes=[box_shape([0,0,0],[sx,sy,sz],color)]
        if label in ('refrigerator','cabinet'):
            for zh in (-sz*.1,sz*.30): shapes.append(box_shape([sx*.30,-sy/2-.025,zh],[.04,.04,sz*.23],[.12,.12,.12]))
        elif label=='microwave': shapes.append(box_shape([-.05,-sy/2-.01,0],[sx*.65,.025,sz*.65],[.025,.025,.025]))
        elif label=='television': shapes.append(box_shape([sx/2+.01,0,.05],[.025,sy*.90,sz*.60],[.05,.10,.17]))
        elif label=='bed':
            shapes.append(box_shape([0,sy*.32,sz*.53],[sx*.8,sy*.22,.12],[.9,.9,.9]))
    rgb=[(index*53+37)%250+1,(index*97+19)%250+1,(index*131+11)%250+1]
    o['recognition_rgb']=rgb
    return f'''DEF {o['id']} Solid {{
 translation {x} {y} {z}
 name "{o['id']}" model "{o['id']}"
 recognitionColors [ {' '.join(str(v/255) for v in rgb)} ]
 children [ {' '.join(shapes)} ]
 boundingObject Box {{ size {sx} {sy} {sz} }}
}}'''


def robot(start):
    wheels=[]
    for name,x,y in [('fl',.1166,.108057),('fr',.1166,-.108057),
                     ('bl',-.1166,.108057),('br',-.1166,-.108057)]:
        wheels.append(f'''HingeJoint {{
 jointParameters HingeJointParameters {{ axis 0 1 0 anchor {x} {y} -0.04 }}
 device [ RotationalMotor {{ name "wheel_{name}" maxVelocity 12 maxTorque 10 }} ]
 endPoint Solid {{ name "wheel_body_{name}" translation {x} {y} -0.04 rotation 1 0 0 1.57079632679
 children [ Shape {{ appearance PBRAppearance {{ baseColor 0.04 0.04 0.04 roughness 1 metalness 0 }} geometry Cylinder {{ radius 0.06 height 0.035 subdivision 16 }} }} ]
 contactMaterial "wheel" boundingObject Cylinder {{ radius 0.06 height 0.035 }} physics Physics {{ density -1 mass 0.15 }} }}
}}''')
    return f'''DEF ROBOT Robot {{
 translation {start[0]} {start[1]} 0.10 rotation 0 0 1 {start[2]}
 name "room_robot" controller "<extern>" supervisor TRUE
 children [
 {box_shape([0,0,0],[.32,.18,.08],[.25,.3,.38])}
 {box_shape([0,0,.25],[.04,.04,.5],[.3,.3,.3])}
 {' '.join(wheels)}
 Lidar {{ name "lidar" translation 0 0 0.15 horizontalResolution 360 fieldOfView 6.28318530718 numberOfLayers 1 minRange 0.05 maxRange 12 near 0.02 }}
 Camera {{ name "rgb" translation 0.12 0 0.5 width 640 height 480 fieldOfView 1.4 near 0.03 far 12 recognition Recognition {{ maxRange 10 occlusion 2 segmentation TRUE frameThickness 0 }} }}
 RangeFinder {{ name "depth" translation 0.12 0 0.5 width 640 height 480 fieldOfView 1.4 near 0.03 minRange 0.05 maxRange 10 }}
 ]
 boundingObject Box {{ size 0.32 0.18 0.08 }}
 physics Physics {{ density -1 mass 5 }}
}}'''


def inside(x,y,b):
    return b[0] <= x <= b[2] and b[1] <= y <= b[3]


def generate(s):
    layout=s['id']; bounds=s['bounds']; resolution=s['resolution']
    bodies=[]
    for i,w in enumerate(s['walls']):
        p=w['position']; z=w['size']
        bodies.append(f'DEF WALL_{i} Solid {{ name "wall_{i}" translation {p[0]} {p[1]} {p[2]} children [ Shape {{ appearance PBRAppearance {{ baseColor 0.83 0.82 0.76 roughness 1 metalness 0 }} geometry Box {{ size {z[0]} {z[1]} {z[2]} }} }} ] boundingObject Box {{ size {z[0]} {z[1]} {z[2]} }} }}')
    bodies += [furniture(o,i+1) for i,o in enumerate(s['objects'])]
    cx,cy=(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2
    world=f'''#VRML_SIM R2025a utf8
WorldInfo {{ basicTimeStep 32 coordinateSystem "ENU" randomSeed 1 contactProperties [ ContactProperties {{ material1 "wheel" coulombFriction [ 0.02, 0.8, 0.8 ] frictionRotation 0 0 bounce 0 softCFM 0.0001 }} ] }}
Viewpoint {{ orientation 1 0 0 0 position {cx} {cy} 20 }}
Background {{ skyColor [ 0.65 0.75 0.85 ] }}
DirectionalLight {{ direction -0.3 0.2 -1 intensity 1 ambientIntensity 0.65 castShadows FALSE }}
DEF FLOOR Solid {{ translation {cx} {cy} -0.05 children [ Shape {{ appearance PBRAppearance {{ baseColor 0.66 0.62 0.52 roughness 1 metalness 0 }} geometry Box {{ size {bounds[2]-bounds[0]} {bounds[3]-bounds[1]} 0.1 }} }} ] boundingObject Box {{ size {bounds[2]-bounds[0]} {bounds[3]-bounds[1]} 0.1 }} }}
{chr(10).join(bodies)}
{robot(s['start'])}
'''
    worldpath=ROOT/'assets/worlds'/f'{layout}.wbt'; worldpath.parent.mkdir(parents=True,exist_ok=True);worldpath.write_text(world)
    s['world_sha256']=hashlib.sha256(world.encode()).hexdigest()
    save(ROOT/'assets/scenes'/f'{layout}.json',s)
    obstacles=[]
    for o in s['walls']+s['objects']:
        x,y=o['position'][:2];sx,sy=o['size'][:2]
        obstacles.append([x-sx/2,y-sy/2,x+sx/2,y+sy/2])
    public=dict(schema_version=1,layout_id=layout,bounds=bounds,resolution=resolution,
                robot_radius=s['robot_radius'],rooms=[dict(id=r['id'],bounds=r['bounds']) for r in s['rooms']],
                obstacles=obstacles,portals=s['portals'],world_sha256=s['world_sha256'])
    # Geometric room centers and 4 interior sample points; no object-derived poses.
    points=[]
    for r in s['rooms']:
        x0,y0,x1,y1=r['bounds']
        for fx,fy in [(.5,.5),(.25,.25),(.75,.25),(.25,.75),(.75,.75)]:
            x,y=x0+(x1-x0)*fx,y0+(y1-y0)*fy
            if not any(inside(x,y,[b[0]-.3,b[1]-.3,b[2]+.3,b[3]+.3]) for b in obstacles):
                points.append(dict(id=f'p{len(points):03d}',room_id=r['id'],position=[x,y]))
    public['waypoints']=points;save(ROOT/'assets/maps'/f'{layout}.geometry.json',public)
    width=round((bounds[2]-bounds[0])/resolution);height=round((bounds[3]-bounds[1])/resolution)
    pixels=bytearray()
    for row in range(height-1,-1,-1):
        y=bounds[1]+(row+.5)*resolution
        for col in range(width):
            x=bounds[0]+(col+.5)*resolution
            free=any(inside(x,y,r['bounds']) for r in s['rooms']) and not any(inside(x,y,b) for b in obstacles)
            pixels.append(254 if free else 0)
    pgm=ROOT/'assets/maps'/f'{layout}.pgm';pgm.write_bytes(f'P5\n{width} {height}\n255\n'.encode()+pixels)
    (pgm.with_suffix('.yaml')).write_text(f'image: {layout}.pgm\nmode: trinary\nresolution: {resolution}\norigin: [{bounds[0]}, {bounds[1]}, 0.0]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    snapshot=ROOT/'memory'/layout/'snapshot_v1';snapshot.mkdir(parents=True,exist_ok=True)
    topology=dict(schema_version=1,layout_id=layout,edges=[dict(p,status='open',traversability='geometry_checked_pending_live_nav') for p in s['portals']])
    records={'topology.json':topology}
    for r in s['rooms']:
        objects=[{k:v for k,v in o.items() if k not in ('recognition_rgb','color')} for o in s['objects'] if o['room_id']==r['id']]
        records[f"rooms/{r['id']}.json"]=dict(schema_version=1,room_id=r['id'],label=r['label'],bounds=r['bounds'],objects=objects,source='simulator_scene',timestamp='scene_snapshot_v1',evidence=[])
    manifest=dict(schema_version=1,snapshot_id=f'{layout}-v1-{s["world_sha256"][:12]}',layout_id=layout,frame_id='map',world_sha256=s['world_sha256'])
    publish_snapshot(snapshot,records,manifest,validate=MemoryStore)
    return s


def main():
    state=ROOT/'.runtime/webots.json'
    if state.exists():
        try:os.kill(json.loads(state.read_text())['pid'],0)
        except ProcessLookupError:pass
        else:raise SystemExit('Stop the course simulator before regenerating world/map/memory assets.')
    built=[generate(s) for s in scenes()]
    tasks=[];answers={}
    specs={
      'layout_a':[('Go to the refrigerator.','o08',[1,2,0]),('Go to the blue couch.','o01',[10,2,math.pi]),('Find the red chair in the office.','o05',[10,2,math.pi]),('Go to the cabinet near the desk.','o06',[1,2,0]),('Find the microwave in the office.','o07',[1,2,0])],
      'layout_b':[('Go to the refrigerator.','o04',[-8,-4,0]),('Go to the blue couch.','o01',[-1.9,-5,math.pi]),('Find the red chair in the kitchen.','o06',[-7.7,-10,0]),('Go to the cabinet in the bedroom.','o08',[-8,-4,0]),('Find the microwave in the living room.','o10',[-1.9,-5,math.pi])]
    }
    for layout,rows in specs.items():
        for i,(instruction,target,start) in enumerate(rows):
            tid=f'{layout}_task_{i+1}';tasks.append(dict(id=tid,layout=layout,instruction=instruction,start=start,split='test'));answers[tid]=target
    save(ROOT/'evaluation/tasks.json',tasks);save(ROOT/'evaluation/answers.json',answers)
    pilot=[]
    for s in built:
        starts=([[10,2,math.pi],[6,2,math.pi]] if s['id']=='layout_a'
                else [[-7.7,-10,0],[-1.9,-5,math.pi]])
        for target,start in zip(['o02','o03'],starts):
            o=next(o for o in s['objects'] if o['id']==target)
            # Pilot target instructions are distinct from the fixed formal task list.
            pilot.append(dict(id=f"{s['id']}_pilot_{target}",layout=s['id'],instruction=f"Go to the {o['label']}.",target_id=target,start=start,split='pilot'))
    save(ROOT/'evaluation/pilot_tasks.json',pilot)
    print('Generated two worlds, geometric maps, ideal snapshots and separate evaluation task/answer files.')


if __name__=='__main__':
    main()

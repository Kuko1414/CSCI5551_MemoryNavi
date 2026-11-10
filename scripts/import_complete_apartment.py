#!/usr/bin/env python3
"""Attach the course robot to Webots' official apartment and export its map."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = 'complete_apartment'
START = [-8., -4., 0.]


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n')


def prepare():
    from generate_worlds import robot

    source = Path(os.environ.get('WEBOTS_HOME', '/usr/local/webots')) / 'projects/samples/environments/indoor/worlds/complete_apartment.wbt'
    original = source.read_text()
    world = original.replace('basicTimeStep 16', '''basicTimeStep 32
  contactProperties [ ContactProperties { material1 "wheel" coulombFriction [ 0.02, 0.8, 0.8 ] frictionRotation 0 0 bounce 0 softCFM 0.0001 } ]''')
    path = ROOT / 'assets/worlds' / (LAYOUT + '.wbt')
    path.write_text(world + '\n' + robot(START) + '\n')
    save_json(ROOT / 'assets/scenes' / (LAYOUT + '.json'), {
        'schema_version': 1, 'id': LAYOUT, 'start': START, 'objects': [],
        'world_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'source': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'evaluation_annotations': 'not configured for this development scene',
    })
    print(path)


def node_field(node, name):
    return node.getBaseNodeField(name) if node.isProto() else node.getField(name)


def children(node):
    from controller import Field

    for name in ('children', 'endPoint'):
        field = node_field(node, name)
        if field is None:
            continue
        if field.getType() == Field.MF_NODE:
            yield from (field.getMFNode(i) for i in range(field.getCount()))
        elif field.getType() == Field.SF_NODE:
            child = field.getSFNode()
            if child is not None:
                yield child


def transform(node):
    matrix = np.eye(4)
    translation = node_field(node, 'translation')
    rotation = node_field(node, 'rotation')
    scale = node_field(node, 'scale')
    if translation is not None:
        matrix[:3, 3] = translation.getSFVec3f()
    if rotation is not None:
        x, y, z, angle = rotation.getSFRotation()
        axis = np.array([x, y, z])
        cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
        matrix[:3, :3] = np.eye(3) * math.cos(angle) + (1 - math.cos(angle)) * np.outer(axis, axis) + math.sin(angle) * cross
    if scale is not None:
        matrix[:3, :3] = matrix[:3, :3] @ np.diag(scale.getSFVec3f())
    return matrix


def points(node):
    kind = node.getBaseTypeName()
    field = lambda name: node_field(node, name)
    if kind == 'Box':
        half = np.array(field('size').getSFVec3f()) / 2
        return np.array(list(itertools.product((-1, 1), repeat=3))) * half
    if kind == 'Plane':
        half = np.array(field('size').getSFVec2f()) / 2
        return np.array([[x * half[0], y * half[1], 0.] for x, y in itertools.product((-1, 1), repeat=2)])
    if kind in ('Cylinder', 'Capsule', 'Sphere'):
        radius = field('radius').getSFFloat()
        height = radius * 2 if kind == 'Sphere' else field('height').getSFFloat() + (2 * radius if kind == 'Capsule' else 0)
        return np.array([[radius * math.cos(a), radius * math.sin(a), z] for a in np.linspace(0, 2 * math.pi, 32, endpoint=False) for z in (-height / 2, height / 2)])
    if kind == 'IndexedFaceSet':
        coords = node_field(field('coord').getSFNode(), 'point')
        return np.array([coords.getMFVec3f(i) for i in range(coords.getCount())])
    return None


def collision_polygons(node, matrix, polygons, types):
    kind = node.getBaseTypeName()
    matrix = matrix @ transform(node)
    if kind == 'Shape':
        collision_polygons(node_field(node, 'geometry').getSFNode(), matrix, polygons, types)
        return
    vertices = points(node)
    if vertices is not None:
        types[kind] = types.get(kind, 0) + 1
        vertices = (matrix @ np.column_stack((vertices, np.ones(len(vertices)))).T).T[:, :3]
        if vertices[:, 2].max() > .04 and vertices[:, 2].min() < .7:
            polygons.append(vertices[:, :2])
    else:
        for child in children(node):
            collision_polygons(child, matrix, polygons, types)


def collect(node, polygons, types):
    if node.getDef() == 'ROBOT':
        return
    bounding = node_field(node, 'boundingObject')
    if bounding is not None and bounding.getSFNode() is not None:
        collision_polygons(bounding.getSFNode(), np.array(node.getPose()).reshape(4, 4), polygons, types)
    for child in children(node):
        collect(child, polygons, types)


def export_map():
    import cv2
    from controller import Supervisor

    robot = Supervisor()
    robot.step(32)
    root = robot.getRoot()
    for node in list(children(root)):
        if node.getTypeName() == 'Viewpoint':
            node.getField('position').setSFVec3f([-6.25, -6.5, 33.])
            node.getField('orientation').setSFRotation([0., 1., 0., math.pi / 2])
        elif node.getDef() == 'ROOF':
            node.remove()
        elif node.getTypeName() == 'Door':
            node.getField('position').setSFFloat(math.pi / 2)
    robot.step(32)
    polygons, types = [], {}
    collect(root, polygons, types)
    floors = []
    floor = robot.getFromDef('FLOOR')
    for node in children(floor):
        plane = node_field(next(children(node)), 'geometry').getSFNode()
        vertices = points(plane)
        pose = np.array(node.getPose()).reshape(4, 4)
        polygon = (pose @ np.column_stack((vertices, np.ones(len(vertices)))).T).T[:, :2]
        floors.append((node.getDef(), polygon))
    corners = np.concatenate([polygon for _, polygon in floors])
    lower, upper = np.floor(corners.min(axis=0) - .5), np.ceil(corners.max(axis=0) + .5)
    resolution = .05
    width, height = np.rint((upper - lower) / resolution).astype(int)
    image = np.zeros((height, width), dtype=np.uint8)

    def pixels(polygon):
        return np.rint((polygon - lower) / resolution).astype(np.int32)

    for _, polygon in floors:
        cv2.fillConvexPoly(image, cv2.convexHull(pixels(polygon)), 254)
    for polygon in polygons:
        cv2.fillConvexPoly(image, cv2.convexHull(pixels(polygon)), 0)
    map_dir = ROOT / 'assets/maps'
    (map_dir / (LAYOUT + '.pgm')).write_bytes(f'P5\n{width} {height}\n255\n'.encode() + np.flipud(image).tobytes())
    (map_dir / (LAYOUT + '.yaml')).write_text(f'image: {LAYOUT}.pgm\nmode: trinary\nresolution: {resolution}\norigin: [{lower[0]}, {lower[1]}, 0.0]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n')
    world = ROOT / 'assets/worlds' / (LAYOUT + '.wbt')
    robot.worldSave(str(world))
    digest = hashlib.sha256(world.read_bytes()).hexdigest()
    rooms = [dict(id=name.lower(), bounds=[*polygon.min(axis=0), *polygon.max(axis=0)]) for name, polygon in floors]
    public = dict(schema_version=1, layout_id=LAYOUT, bounds=[*lower, *upper], resolution=resolution,
                  robot_radius=.24, rooms=rooms, portals=[], waypoints=[], world_sha256=digest,
                  obstacles=[[*polygon.min(axis=0), *polygon.max(axis=0)] for polygon in polygons])
    save_json(map_dir / (LAYOUT + '.geometry.json'), public)
    scene_path = ROOT / 'assets/scenes' / (LAYOUT + '.json')
    scene = json.loads(scene_path.read_text())
    scene.update(world_sha256=digest, bounds=public['bounds'], rooms=rooms, resolution=resolution)
    save_json(scene_path, scene)
    out = ROOT / 'results/complete_apartment'
    out.mkdir(parents=True, exist_ok=True)

    def inventory(node):
        if node.isProto() and node.getBaseTypeName() in ('Solid', 'Robot'):
            yield dict(type=node.getTypeName(), name=node_field(node, 'name').getSFString(),
                       position=node.getPosition())
        elif node.getDef() not in ('FLOOR', 'ROBOT'):
            for child in children(node):
                yield from inventory(child)

    save_json(out / 'objects.json', list(inventory(root)))
    robot.step(32)
    robot.exportImage(str(out / 'overview.jpg'), 95)
    save_json(out / 'map_export.json', dict(rooms=rooms, collision_types=types, polygons=len(polygons),
                                          map_size=[int(width), int(height)], world_sha256=digest))
    print(json.dumps(dict(rooms=rooms, collision_types=types, polygons=len(polygons))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'export'])
    args = parser.parse_args()
    {'prepare': prepare, 'export': export_map}[args.command]()

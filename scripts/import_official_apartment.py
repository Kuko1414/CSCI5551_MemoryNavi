#!/usr/bin/env python3
"""Prepare the official R2025a apartment without changing its scene geometry."""
import hashlib
import json
import math
import re
from pathlib import Path

from generate_worlds import robot

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT/'assets/worlds/upstream/complete_apartment.wbt'
BASE = 'https://raw.githubusercontent.com/cyberbotics/webots/R2025a/'


def block(text, start):
    depth = 0
    for match in re.finditer(r'"(?:\\.|[^"\\])*"|[{}]', text[start:]):
        value = match.group()
        if value == '{': depth += 1
        elif value == '}':
            depth -= 1
            if depth == 0:
                return text[start:start+match.end()]
    raise ValueError('Unclosed official world node')


def floor_regions(source):
    floor = block(source, source.index('DEF FLOOR Solid'))
    offset = list(map(float, re.search(r'translation\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', floor).groups()))
    regions = []
    for match in re.finditer(r'DEF (\w+) Pose\s*\{', floor):
        node = block(floor, match.start())
        translation = list(map(float, re.search(r'translation\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', node).groups()))
        rotation = re.search(r'rotation\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', node)
        angle = float(rotation.group(4))*float(rotation.group(3)) if rotation else 0.
        size = list(map(float, re.search(r'geometry Plane\s*\{\s*size\s+([\d.]+)\s+([\d.]+)', node).groups()))
        polygon = [[offset[0]+translation[0]+math.cos(angle)*x-math.sin(angle)*y,
                    offset[1]+translation[1]+math.sin(angle)*x+math.cos(angle)*y]
                   for x,y in [(-size[0]/2,-size[1]/2),(size[0]/2,-size[1]/2),
                               (size[0]/2,size[1]/2),(-size[0]/2,size[1]/2)]]
        regions.append(dict(id=f'r{len(regions)}', source_def=match.group(1), polygon=polygon,
                            bounds=[min(p[0] for p in polygon), min(p[1] for p in polygon),
                                    max(p[0] for p in polygon), max(p[1] for p in polygon)]))
    return regions


def main():
    original = UPSTREAM.read_bytes()
    source = original.decode()
    source_hash = hashlib.sha256(original).hexdigest()
    regions = floor_regions(source)
    runtime = source.replace('webots://', BASE)
    contact = ('\n  randomSeed 1\n  contactProperties [ ContactProperties { material1 "wheel" '
               'coulombFriction [ 0.02, 0.8, 0.8 ] frictionRotation 0 0 bounce 0 softCFM 0.0001 } ]')
    runtime = runtime.replace('WorldInfo {', 'WorldInfo {'+contact, 1)
    start = [-8.5, -4.5, 0.]
    runtime += '\n# CSCI5551 robot attachment; official environment above is retained.\n'+robot(start)+'\n'
    path = ROOT/'assets/worlds/complete_apartment_official.wbt'
    path.write_text(runtime)
    scene = dict(id='complete_apartment', source='official Webots R2025a complete_apartment',
                 upstream_url=BASE+'projects/samples/environments/indoor/worlds/complete_apartment.wbt',
                 upstream_sha256=source_hash, world_sha256=hashlib.sha256(runtime.encode()).hexdigest(),
                 start=start, robot_radius=.24, resolution=.05, rooms=regions, objects=[],
                 semantic_memory_ready=False, evaluation_ready=False,
                 map_source='runtime collision boundingObjects; no task labels',
                 geometry_height_band_m=[.02,.65])
    (ROOT/'assets/scenes/complete_apartment_official.json').write_text(json.dumps(scene,indent=2)+'\n')
    sources_path = ROOT/'assets/sources.json'
    sources = json.loads(sources_path.read_text())
    sources['official_apartment'] = dict(url=scene['upstream_url'], revision='R2025a',
        sha256=source_hash, retained_original='assets/worlds/upstream/complete_apartment.wbt',
        runtime_world='assets/worlds/complete_apartment_official.wbt',
        modifications=['resolve webots:// URLs to pinned R2025a resources',
                       'add current room_robot and wheel contact properties/random seed'],
        environment_geometry='unchanged, including original doors and furniture')
    sources_path.write_text(json.dumps(sources,indent=2)+'\n')
    print(json.dumps(dict(world=str(path),upstream_sha256=source_hash, floor_regions=len(regions))))


if __name__ == '__main__': main()

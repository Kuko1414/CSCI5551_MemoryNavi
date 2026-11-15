"""Preserve the official environment while adding the course robot."""
import hashlib
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from import_official_apartment import floor_regions, BASE


def test_official_scene_is_unchanged_after_world_configuration():
    original = (ROOT/'assets/worlds/upstream/complete_apartment.wbt').read_text()
    runtime = (ROOT/'assets/worlds/complete_apartment_official.wbt').read_text()
    assert hashlib.sha256(original.encode()).hexdigest() == 'e1d2abd9a73e30bd718499a706781178b6e227efc17851abd88e4022b1d5578a'
    environment = runtime.split('# CSCI5551 robot attachment;')[0].rstrip()
    assert environment[environment.index('Viewpoint {'):] == original[original.index('Viewpoint {'):].replace('webots://', BASE).rstrip()
    assert runtime.count('name "room_robot"') == 1
    assert 'FixedOpenDoorway' not in runtime


def test_floor_regions_use_parent_transform_and_preserve_all_regions():
    regions = floor_regions((ROOT/'assets/worlds/upstream/complete_apartment.wbt').read_text())
    assert len(regions) == 8
    assert {r['source_def'] for r in regions} == {'LIVING_ROOM_1','LIVING_ROOM_2','GARDEN','KITCHEN','CORRIDOR','BATHROOM_1','ROOM_1','ROOM_2'}
    living = next(r for r in regions if r['source_def']=='LIVING_ROOM_1')
    assert np.mean(living['polygon'],axis=0) == pytest.approx([-6.87,-3.30])
    kitchen = next(r for r in regions if r['source_def']=='KITCHEN')
    p = np.array(kitchen['polygon'])
    area = abs(np.dot(p[:,0],np.roll(p[:,1],1))-np.dot(p[:,1],np.roll(p[:,0],1)))/2
    assert area == pytest.approx(6.3*3.6)

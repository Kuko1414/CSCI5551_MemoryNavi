"""Meaningful policy, grounding, persistence and scoring boundary checks."""
import json,math,shutil
from pathlib import Path
import numpy as np
import pytest
from room_memory.memory import MemoryStore,visible_objects
from room_memory.geometry import Geometry,ground_region,filter_scan,bbox_from_1000,boundary_distance
from room_memory.snapshot import publish_snapshot
from room_memory.model import ModelClient
from scoring import score
from budget import freeze_budget

ROOT=Path(__file__).resolve().parents[1]


def test_scan_filter_preserves_supported_near_obstacles():
    assert min(filter_scan([1.,1.,.15,1.,1.]))==1.
    assert min(filter_scan([1.,.15,.15,.15,1.]))==.15
    assert min(filter_scan([float('nan'),1.,1.,1.,1.]))==1.


def test_policy_views_do_not_expose_unselected_objects():
    store=MemoryStore(ROOT/'memory/layout_a/snapshot_v1')
    task=store.query('task_only','Go to the fridge.','r0')
    selected=store.query('selective','Go to the fridge.','r0')
    complete=store.query('complete','Go to the fridge.','r0')
    assert not visible_objects(task) and not task['connections']
    assert selected['selected_room_ids']==['r0','r2']
    assert 'o05' not in visible_objects(selected) and 'o08' in visible_objects(selected)
    assert len(visible_objects(complete))==10
    assert {e['id'] for e in selected['connections']}=={'d0','d1'}


def test_room_disambiguation_and_bounded_expansion():
    store=MemoryStore(ROOT/'memory/layout_a/snapshot_v1')
    assert store.ranked_rooms('red chair in the office')==['r1']
    first=store.query('selective','Find a chair','r0')
    second=store.query('selective','Find a chair','r0',offset=1)
    assert first['has_more'] and not second['has_more']
    assert len(first['rooms'])<len(second['rooms'])
    assert store.ranked_rooms('a nonexistent toaster')==[]


def test_atomic_publication_and_restart(tmp_path):
    original=MemoryStore(ROOT/'memory/layout_a/snapshot_v1')
    records={name:json.loads((original.root/name).read_text()) for name in original.manifest['files']}
    meta={k:v for k,v in original.manifest.items() if k!='files'}
    publish_snapshot(tmp_path,records,meta,validate=MemoryStore)
    before=(tmp_path/'CURRENT').read_text()
    with pytest.raises(RuntimeError):
        publish_snapshot(tmp_path,records,dict(meta,snapshot_id='interrupted'),validate=lambda _:(_ for _ in ()).throw(RuntimeError('interrupted')))
    assert (tmp_path/'CURRENT').read_text()==before
    assert MemoryStore(tmp_path).manifest['snapshot_id']==meta['snapshot_id']
    p=MemoryStore(tmp_path).root/'rooms/r0.json';p.write_text('{}')
    with pytest.raises(ValueError,match='snapshot_hash_mismatch'):MemoryStore(tmp_path)


def test_depth_grounding_uses_camera_geometry():
    assert bbox_from_1000([230,360,340,690])==pytest.approx([.23,.36,.34,.69])
    with pytest.raises(ValueError):bbox_from_1000([.23,.36,.34,.69])
    depth=np.full((480,640),2.,dtype=np.float32)
    k=[400.,0.,320.,0.,400.,240.,0.,0.,1.]
    target=ground_region([.4,.4,.6,.6],depth,k,[1.,2.,math.pi/2])
    assert target[:2]==pytest.approx([1.,4.12])
    depth[:]=np.nan
    with pytest.raises(ValueError,match='depth_unavailable'):ground_region([.4,.4,.6,.6],depth,k,[0,0,0])
    with pytest.raises(ValueError,match='invalid_bbox'):ground_region([-1,0,1,1],depth,k,[0,0,0])


def test_geometry_candidates_are_opaque_and_reachable():
    geometry=Geometry(ROOT/'assets/maps/layout_a.geometry.json')
    assert math.isfinite(geometry.path_length([1,2],[10,2]))
    assert not math.isfinite(geometry.path_length([1,2],[4,3.5]))
    assert all(set(p)=={'id','room_id','position'} for p in geometry.candidates())
    goal=geometry.approach([11.4,3.1],[1,2],[.75,.75])
    assert geometry.free(*goal[:2])


def test_non_square_objects_have_boundary_based_standoff():
    geometry=Geometry(ROOT/'assets/maps/layout_b.geometry.json')
    memory=MemoryStore(ROOT/'memory/layout_b/snapshot_v1')
    for oid in ['o01','o03','o07']:
        obj=memory.objects[oid];goal=geometry.approach(obj['position'],[-1.9,-5],obj['size'])
        assert boundary_distance(goal,obj)==pytest.approx(.55)


def test_scoring_requires_stop_frame_visibility_stationarity_and_no_collision():
    obj={'id':'o1','position':[0,0,0],'size':[1,1,1]}
    result={'episode':2,'stop_observation_id':5,'status':'stopped','reason':'model_declared_done'}
    frame=dict(episode=2,observation_id=5,pose=[1.25,0,0],speed=0.,angular_speed=0.,contact_count=0,
               visible_pixels={'o1':64},path_length_m=2.)
    assert score(result,[frame],obj)['success']
    for changed in [dict(visible_pixels={'o1':63}),dict(contact_count=1),dict(speed=.03),dict(pose=[1.251,0,0])]:
        assert not score(result,[dict(frame,**changed)],obj)['success']
    assert not score(dict(result,status='budget_exhausted'),[frame],obj)['success']
    assert not score(result,[],obj)['score_available']
    earlier=dict(frame,observation_id=4,contact_count=1)
    assert not score(result,[earlier,frame],obj)['success']


def test_pilot_budget_includes_failed_attempts():
    rows=[dict(model=m,policy=p,task=t,online_seconds=100.,status='stopped')
          for m in ['m1','m2'] for p in ['task_only','complete','selective'] for t in range(4)]
    assert freeze_budget(rows)['budget_seconds']==150
    for r in rows[-4:]:r.update(status='failed',online_seconds=300.)
    assert freeze_budget(rows)['budget_seconds']==360
    with pytest.raises(ValueError):freeze_budget(rows[:-1])


def test_model_whitelist_rejects_unapproved_fallbacks():
    whitelist=json.loads((ROOT/'configs/model_allowlist.json').read_text())
    with pytest.raises(ValueError,match='model_not_allowed'):
        ModelClient({'base_model_id':'Qwen/Qwen3.5-4B'},whitelist)

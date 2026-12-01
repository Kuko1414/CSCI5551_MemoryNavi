"""Use the published fixture through the real loader and toolkit adapter."""
import importlib.util
import json
from pathlib import Path
import tarfile

import pytest
from spatial_memory.snapshot import Snapshot
from spatial_memory.frames import FrameStore,sha256

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'tests/fixtures/spatial_memory_v2'


def test_fixture_loads_binary_resources_and_is_marked_synthetic():
    snapshot=Snapshot(FIXTURE)
    assert len(snapshot.rooms)==2 and len(snapshot.objects)==2
    assert snapshot.manifest['source']=='synthetic_fixture'
    record,path=snapshot.evidence('e0')
    meta,rgb,depth=FrameStore(path.parent.parent).load(record['image_id'])
    assert rgb.shape==(480,640,3) and depth.shape==(480,640)
    assert meta['source_kind']=='synthetic_fixture' and record['review_status']=='unverified'


def test_toolkit_queries_the_two_rooms_from_the_authorized_snapshot():
    pytest.importorskip('agno')
    from agent.tools.room_memory import RoomMemoryTools
    from spatial_memory.memory import MemoryView
    view=MemoryView(Snapshot(FIXTURE), 'complete', 'List rooms')
    result=RoomMemoryTools(view).query_room_memory()
    assert result['count']==2
    assert result['layout_id']=='synthetic_fixture'
    assert {r['id'] for r in result['records']}=={'r0','r1'}
    assert result['semantic_counts']['objects']==2
    assert result['snapshot_id']==view.store.manifest['snapshot_id']


def test_archive_install_and_checksum_failure_preserve_published_version(tmp_path):
    spec=importlib.util.spec_from_file_location('snapshot_cli',ROOT/'scripts/spatial_memory.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    original=Snapshot(FIXTURE);archive=tmp_path/'fixture.tar.gz'
    with tarfile.open(archive,'w:gz') as stream:stream.add(original.root,arcname='versions/'+original.root.name)
    dest=tmp_path/'installed';installed=module.install(archive,sha256(archive),dest)
    assert installed.manifest==original.manifest
    pointer=(dest/'CURRENT').read_bytes()
    with pytest.raises(ValueError,match='archive_hash_mismatch'):module.install(archive,'0'*64,dest)
    assert (dest/'CURRENT').read_bytes()==pointer

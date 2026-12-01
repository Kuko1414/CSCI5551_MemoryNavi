"""Capture identity, snapshot integrity and depth projection."""
import hashlib,json,math,shutil
from pathlib import Path
from types import SimpleNamespace as S

import numpy as np
import pytest

from spatial_memory.frames import FrameStore,frame_metadata,project_frame,pose_matrix
from spatial_memory.snapshot import Snapshot
from spatial_memory.frames import json_bytes,sha256


def metadata(session='a'*32,episode=1,oid=1,yaw=0.):
    pose=S(header=S(frame_id='map'),pose=S(position=S(x=1.,y=2.,z=.1),
         orientation=S(x=0.,y=0.,z=math.sin(yaw/2),w=math.cos(yaw/2))))
    info=S(header=S(frame_id='camera_optical_frame',stamp=S(sec=5,nanosec=160000000)),
           width=640,height=480,k=[400.,0.,320.,0.,400.,240.,0.,0.,1.],p=[0.]*12,d=[0.]*5,distortion_model='plumb_bob')
    return frame_metadata('fixture','b'*64,session,episode,oid,pose,info)


def test_camera_transform_maps_optical_forward_using_capture_pose():
    m=metadata(yaw=math.pi/2);t=np.array(m['T_map_camera'])
    assert t[:3,3]==pytest.approx([1.,2.12,.6])
    assert (t@np.array([0.,0.,2.,1.]))[:3]==pytest.approx([1.,4.12,.6])
    assert pose_matrix([0,0,0],[0,0,0,2])==pytest.approx(np.eye(4))


def copied_snapshot(tmp_path):
    fixture = Path(__file__).parent / 'fixtures/spatial_memory_v2'
    dest = tmp_path / 'fixture'
    shutil.copytree(fixture, dest)
    return dest, dest / (dest / 'CURRENT').read_text().strip()


def test_v2_binary_assets_and_pinned_reload(tmp_path):
    root, version = copied_snapshot(tmp_path)
    snapshot = Snapshot(root, snapshot_id=version.name)
    assert snapshot.manifest == Snapshot(root).manifest
    resource = next(version.glob('evidence/images/*/rgb.jpg'))
    resource.write_bytes(b'damaged')
    with pytest.raises(ValueError, match='snapshot_hash_mismatch'):
        Snapshot(root)


def test_public_geometry_rejects_semantic_labels(tmp_path):
    root, version = copied_snapshot(tmp_path)
    geometry_file = version / 'geometry.json'
    geometry = json.loads(geometry_file.read_text())
    geometry['rooms'][0]['label'] = 'kitchen'
    geometry_file.write_bytes(json_bytes(geometry))
    manifest_file = version / 'manifest.json'
    manifest = json.loads(manifest_file.read_text())
    manifest['files']['geometry.json'] = sha256(geometry_file)
    del manifest['snapshot_id']
    manifest['snapshot_id'] = hashlib.sha256(json_bytes(manifest)).hexdigest()[:20]
    manifest_file.write_bytes(json_bytes(manifest))
    with pytest.raises(ValueError, match='semantic_public_geometry'):
        Snapshot(root)


def test_bundle_round_trip_session_scope_and_capture_projection(tmp_path):
    cv2=pytest.importorskip('cv2');store=FrameStore(tmp_path)
    rgb=np.zeros((480,640,3),np.uint8);rgb[:,:,0]=150
    depth=np.full((480,640),2.0004,np.float32);depth[0,:3]=[0,np.nan,np.inf]
    m=metadata(yaw=math.pi/2);store.set_active('fixture','b'*64,'a'*32,1);store.put(rgb,depth,m)
    assert store.resolve(observation_id=1,current_only=True)==m['image_id']
    result=project_frame(store,m['image_id'],[400,400,600,600])
    assert result['surface_point'][:2]==pytest.approx([1.,4.1204],abs=1e-6)
    assert result['crop']['roi_pixels']==[256,192,384,288]
    png=cv2.imread(str(tmp_path/m['image_id']/'depth_mm.png'),cv2.IMREAD_UNCHANGED)
    assert png.shape==(480,640) and png.dtype==np.uint16
    assert list(png[0,:3])==[0,0,0]
    valid=np.isfinite(depth)&(depth>0);assert np.max(abs(png[valid]*.001-depth[valid]))<.001
    second=metadata(session='c'*32,yaw=0.);store.set_active('fixture','b'*64,'c'*32,1);store.put(rgb,depth,second)
    assert store.resolve(observation_id=1,current_only=True)==second['image_id']
    with pytest.raises(ValueError,match='stale_capture_scope'):store.resolve(m['image_id'],current_only=True)
    # Archived data is still readable and uses its original transform.
    assert project_frame(store,m['image_id'],[400,400,600,600])['surface_point']==pytest.approx(result['surface_point'])
    store.set_active('fixture','b'*64,'c'*32,2)
    with pytest.raises(FileNotFoundError):store.resolve(observation_id=1,current_only=True)


def test_same_image_id_cannot_overwrite_different_pixels(tmp_path):
    pytest.importorskip('cv2');store=FrameStore(tmp_path);m=metadata()
    rgb=np.zeros((480,640,3),np.uint8);d=np.ones((480,640),np.float32)
    store.put(rgb,d,m);store.put(rgb,d,m)
    rgb[0,0]=255
    with pytest.raises(ValueError,match='image_id_content_conflict'):store.put(rgb,d,m)

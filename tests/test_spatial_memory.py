"""Capture identity, geometry, publication and leakage boundaries."""
import copy,json,math
from pathlib import Path
from types import SimpleNamespace as S

import numpy as np
import pytest

from spatial_memory.frames import FrameStore,frame_metadata,project_frame,pose_matrix
from spatial_memory.snapshot import Snapshot,publish_snapshot
from spatial_memory.geometry import room_for,open_connections


def metadata(session='a'*32,episode=1,oid=1,yaw=0.):
    pose=S(header=S(frame_id='map'),pose=S(position=S(x=1.,y=2.,z=.1),
         orientation=S(x=0.,y=0.,z=math.sin(yaw/2),w=math.cos(yaw/2))))
    info=S(header=S(frame_id='camera_optical_frame',stamp=S(sec=5,nanosec=160000000)),
           width=640,height=480,k=[400.,0.,320.,0.,400.,240.,0.,0.,1.],p=[0.]*12,d=[0.]*5,distortion_model='plumb_bob')
    return frame_metadata('fixture','b'*64,session,episode,oid,pose,info)


def records():
    return {'rooms/r0.json':{'schema_version':2,'record_type':'room','room_id':'r0','label':'fixture room','aliases':[],
                            'bounds':[0,0,3,3],'polygon':[[0,0],[3,0],[3,3],[0,3]],'objects':[],'evidence_ids':[],'evidence_status':'not_captured'},
            'topology.json':{'schema_version':2,'edges':[]},
            'geometry.json':{'schema_version':2,'rooms':[{'id':'r0','bounds':[0,0,3,3]}]},
            'evidence.json':{'schema_version':2,'records':{}}}


def meta():
    return {'schema_version':2,'layout_id':'fixture','frame_id':'map','world_sha256':'a'*64,'map_sha256':'b'*64,'coverage':{}}


def test_camera_transform_maps_optical_forward_using_capture_pose():
    m=metadata(yaw=math.pi/2);t=np.array(m['T_map_camera'])
    assert t[:3,3]==pytest.approx([1.,2.12,.6])
    assert (t@np.array([0.,0.,2.,1.]))[:3]==pytest.approx([1.,4.12,.6])
    assert pose_matrix([0,0,0],[0,0,0,2])==pytest.approx(np.eye(4))


def test_v2_binary_assets_and_pinned_reload(tmp_path):
    dest=publish_snapshot(tmp_path,records(),meta(),assets={'extra/blob.bin':b'original'})
    first=Snapshot(tmp_path);assert first.manifest['snapshot_id']==dest.name
    newer=records();newer['rooms/r0.json']['label']='updated'
    publish_snapshot(tmp_path,newer,meta())
    assert Snapshot(tmp_path,snapshot_id=dest.name).manifest==first.manifest
    (dest/'extra/blob.bin').write_bytes(b'damaged')
    with pytest.raises(ValueError,match='snapshot_hash_mismatch'):Snapshot(dest)


def test_interrupted_publication_preserves_current(tmp_path):
    publish_snapshot(tmp_path,records(),meta())
    before=(tmp_path/'CURRENT').read_bytes()
    def reject(_):raise RuntimeError('interrupted')
    with pytest.raises(RuntimeError):publish_snapshot(tmp_path,records(),{**meta(),'changed':True},validate=reject)
    assert (tmp_path/'CURRENT').read_bytes()==before
    assert not list((tmp_path/'versions').glob('.writing-*'))


def test_public_geometry_rejects_semantic_labels(tmp_path):
    r=records();r['geometry.json']['rooms'][0]['label']='kitchen'
    with pytest.raises(ValueError,match='semantic_public_geometry'):publish_snapshot(tmp_path,r,meta())
    assert not (tmp_path/'CURRENT').exists()


def test_snapshot_rejects_unknown_connection_and_path_escape(tmp_path):
    r=records();r['topology.json']['edges']=[{'id':'p0','rooms':['r0','r99']}]
    with pytest.raises(ValueError,match='unknown_portal_room'):publish_snapshot(tmp_path,r,meta())
    with pytest.raises(ValueError,match='invalid_snapshot_path'):publish_snapshot(tmp_path,{'../escape':{}},{'schema_version':2})


def test_polygon_room_assignment_records_overlap_and_unknown():
    rooms=[{'id':'r0','polygon':[[0,0],[2,0],[2,2],[0,2]]},
           {'id':'r1','polygon':[[2,0],[4,0],[4,2],[2,2]]}]
    pytest.importorskip('cv2')
    assert room_for([1,1],rooms)==('r0','center_in_polygon',False)
    assert room_for([2,1],rooms,[[1.9,.5,0],[2.8,1.5,1]])[:2]==('r1','largest_footprint_overlap')
    assert room_for([10,10],rooms)[0] is None


def test_room_adjacency_does_not_create_an_edge_through_a_wall():
    pytest.importorskip('cv2')
    g={'robot_radius':.2,'rooms':[{'id':'r0','bounds':[0,0,2,3],'polygon':[[0,0],[2,0],[2,3],[0,3]]},
                                {'id':'r1','bounds':[2,0,4,3],'polygon':[[2,0],[4,0],[4,3],[2,3]]}],
       'obstacles':[[1.9,0,2.1,3]]}
    assert open_connections(g,[])==[]
    g['obstacles']=[]
    assert len(open_connections(g,[]))==1
    g['obstacles']=[[1.9,0,2.1,1.15],[1.9,1.85,2.1,3.]]
    passage=open_connections(g,[])
    assert len(passage)==1 and .6<=passage[0]['width']<=.75
    assert passage[0]['traversability']['live_verified'] is False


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

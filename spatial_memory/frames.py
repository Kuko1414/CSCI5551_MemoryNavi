"""Immutable synchronized RGB-D bundles and capture-time geometry."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import numpy as np

IMAGE_ID = re.compile(r'img_[0-9a-f]{32}_e\d+_o\d+\Z')
BASE_CAMERA_XYZ = [.12, 0., .5]
BASE_CAMERA_QUAT = [-.5, .5, -.5, .5]


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()


def atomic_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.'+path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json_bytes(value)); stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def pose_matrix(position, quaternion):
    q = np.asarray(quaternion, dtype=float)
    norm = np.linalg.norm(q)
    if norm < 1e-12 or not np.isfinite(norm): raise ValueError('invalid_quaternion')
    x,y,z,w = q/norm
    t = np.eye(4)
    t[:3,:3] = [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
    t[:3,3] = position
    return t


def frame_metadata(layout, world_hash, session, episode, oid, pose, info, source_kind='runtime'):
    """pose/info are ROS messages or compatible duck-typed records."""
    p,q = pose.pose.position, pose.pose.orientation
    xyz,quat = [p.x,p.y,p.z],[q.x,q.y,q.z,q.w]
    stamp = {'sec':info.header.stamp.sec, 'nanosec':info.header.stamp.nanosec}
    t = pose_matrix(xyz,quat) @ pose_matrix(BASE_CAMERA_XYZ,BASE_CAMERA_QUAT)
    return dict(schema_version=2, record_type='frame',
        image_id=f'img_{session}_e{episode}_o{oid}', capture_session_id=session,
        layout_id=layout, world_sha256=world_hash, episode=int(episode), observation_id=int(oid),
        stamp=stamp, frame_id=info.header.frame_id, width=info.width, height=info.height,
        camera_info={'k':list(info.k),'p':list(info.p),'d':list(info.d),
                     'distortion_model':info.distortion_model},
        robot_pose={'frame_id':pose.header.frame_id,'position':xyz,'orientation_xyzw':quat},
        T_map_camera=t.tolist(), transform_convention='p_map = T_map_camera @ p_camera_optical',
        source_kind=source_kind)


def validate_metadata(meta):
    if meta.get('schema_version')!=2 or meta.get('record_type')!='frame': raise ValueError('unsupported_frame_schema')
    if not IMAGE_ID.fullmatch(meta.get('image_id','')): raise ValueError('invalid_image_id')
    expected=f'img_{meta["capture_session_id"]}_e{meta["episode"]}_o{meta["observation_id"]}'
    if meta['image_id']!=expected: raise ValueError('frame_identity_mismatch')
    if meta['width']<=0 or meta['height']<=0: raise ValueError('invalid_image_size')
    t=np.asarray(meta['T_map_camera'],float);k=np.asarray(meta['camera_info']['k'],float)
    if t.shape!=(4,4) or not np.all(np.isfinite(t)) or not np.allclose(t[3],[0,0,0,1]): raise ValueError('invalid_capture_transform')
    if k.shape!=(9,) or not np.all(np.isfinite(k)) or k[0]<=0 or k[4]<=0: raise ValueError('invalid_camera_intrinsics')
    if meta['frame_id']!='camera_optical_frame' or meta['robot_pose']['frame_id']!='map':
        raise ValueError('unsupported_coordinate_frame:'+repr((meta['frame_id'],meta['robot_pose']['frame_id'])))


def default_store():
    return FrameStore(os.getenv('ROOM_MEMORY_OBSERVATIONS_DIR', '/project/results/observations'))


class FrameStore:
    def __init__(self, root): self.root=Path(root)

    def set_active(self, layout, world_hash, session, episode):
        atomic_json(self.root/'ACTIVE.json', dict(layout_id=layout,world_sha256=world_hash,
                    capture_session_id=session,episode=int(episode)))

    def metadata(self, image_id=None, observation_id=None, current_only=False):
        active = None
        if image_id is None or current_only:
            active = json.loads((self.root / 'ACTIVE.json').read_text())
        if image_id is None:
            if observation_id is None:
                raise ValueError('image_reference_required')
            image_id = f'img_{active["capture_session_id"]}_e{active["episode"]}_o{int(observation_id)}'
        if not IMAGE_ID.fullmatch(image_id):
            raise ValueError('invalid_image_id')

        meta = json.loads((self.root / image_id / 'frame.json').read_text())
        validate_metadata(meta)
        if meta['image_id'] != image_id:
            raise ValueError('frame_identity_mismatch')
        if observation_id is not None and meta['observation_id'] != int(observation_id):
            raise ValueError('image_reference_mismatch')
        if current_only and any(meta[key] != value for key, value in active.items()):
            raise ValueError('stale_capture_scope')
        return meta

    def resolve(self, image_id=None, observation_id=None, current_only=False):
        return self.metadata(image_id, observation_id, current_only)['image_id']

    def load(self, image_id=None, observation_id=None, current_only=False):
        meta = self.metadata(image_id, observation_id, current_only)
        folder = (self.root / meta['image_id']).resolve()
        raw = (folder / meta['resources']['raw']['path']).resolve()
        if raw.parent != folder:
            raise ValueError('invalid_resource_path')
        with np.load(raw, allow_pickle=False) as data:
            rgb, depth = data['rgb'], data['depth']
        if rgb.shape != (meta['height'], meta['width'], 3) or depth.shape != rgb.shape[:2] or rgb.dtype != np.uint8 or depth.dtype != np.float32:
            raise ValueError('stored_frame_shape_or_encoding_mismatch')
        return meta, rgb, depth

    def put(self, rgb, depth, meta):
        import cv2
        validate_metadata(meta)
        rgb=np.asarray(rgb);depth=np.asarray(depth,dtype='<f4')
        if rgb.shape!=(meta['height'],meta['width'],3) or depth.shape!=rgb.shape[:2] or rgb.dtype!=np.uint8:
            raise ValueError('frame_shape_or_encoding_mismatch')
        self.root.mkdir(parents=True,exist_ok=True)
        folder=self.root/meta['image_id']
        if folder.exists():
            old,old_rgb,old_depth=self.load(meta['image_id'])
            if any(old.get(k)!=v for k,v in meta.items()) or not np.array_equal(old_rgb,rgb) or not np.array_equal(old_depth,depth,equal_nan=True):
                raise ValueError('image_id_content_conflict')
            return old
        stage=Path(tempfile.mkdtemp(prefix='.writing-',dir=self.root))
        try:
            mm=np.zeros(depth.shape,np.uint16)
            valid=np.isfinite(depth)&(depth>0)&(depth<=65.535)
            mm[valid]=np.rint(depth[valid].astype(float)*1000).astype(np.uint16)
            ok,jpg=cv2.imencode('.jpg',cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,85])
            ok2,png=cv2.imencode('.png',mm,[cv2.IMWRITE_PNG_COMPRESSION,3])
            if not ok or not ok2: raise ValueError('image_encoding_failed')
            (stage/'rgb.jpg').write_bytes(jpg.tobytes());(stage/'depth_mm.png').write_bytes(png.tobytes())
            np.savez_compressed(stage/'raw.npz',rgb=rgb,depth=depth)
            resources={'rgb':dict(path='rgb.jpg',mime_type='image/jpeg',quality=85),
                       'depth':dict(path='depth_mm.png',mime_type='image/png',encoding='16UC1',unit_m=.001,invalid_value=0),
                       'raw':dict(path='raw.npz',depth_encoding='32FC1',depth_unit_m=1.,rgb_encoding='rgb8')}
            for value in resources.values(): value['sha256']=sha256(stage/value['path'])
            result={**meta,'resources':resources}
            (stage/'frame.json').write_bytes(json_bytes(result))
            os.replace(stage,folder)
            return result
        finally:
            if stage.exists(): shutil.rmtree(stage)


def pixel_roi(meta, bbox):
    b=np.asarray(bbox,dtype=float)
    if b.shape!=(4,) or not np.all(np.isfinite(b)) or np.any(b<0) or np.any(b>1000): raise ValueError('bbox_requires_0_to_1000')
    if b[2]-b[0]<10 or b[3]-b[1]<10: raise ValueError('bbox_too_small')
    return [int(round(x*s/1000)) for x,s in zip(b,[meta['width'],meta['height'],meta['width'],meta['height']])]


def project_frame(store, image_id, bbox, standoff=.60):
    meta, _, depth = store.load(image_id)
    return project_depth(meta, depth, bbox, standoff)


def project_depth(meta, depth, bbox, standoff=.60):
    image_id = meta['image_id']
    roi = pixel_roi(meta, bbox)
    x0,y0,x1,y1=roi;u=(x0+x1)/2;v=(y0+y1)/2
    xa,xb=int(x0+(x1-x0)*.25),int(x1-(x1-x0)*.25)
    ya,yb=int(y0+(y1-y0)*.25),int(y1-(y1-y0)*.25)
    patch=depth[ya:max(ya+1,yb),xa:max(xa+1,xb)]
    valid=patch[np.isfinite(patch)&(patch>.08)&(patch<9.5)]
    if valid.size<8 or valid.size/max(patch.size,1)<.25: raise ValueError('depth_unavailable')
    k=meta['camera_info']['k'];z=float(np.median(valid))
    optical=np.array([(u-k[2])*z/k[0],(v-k[5])*z/k[4],z,1.])
    surface=(np.asarray(meta['T_map_camera'])@optical)[:3]
    origin=np.asarray(meta['robot_pose']['position'][:2]);offset=surface[:2]-origin
    distance=float(np.linalg.norm(offset))
    if not np.isfinite(standoff) or standoff<0: raise ValueError('invalid_standoff')
    approach=origin+offset*max(0.,1.-standoff/distance) if distance>0 else origin
    q=meta['robot_pose']['orientation_xyzw'];x,y,z,w=q
    yaw=float(np.arctan2(2*(w*z+x*y),1-2*(y*y+z*z)))
    return dict(image_id=image_id,observation_id=meta['observation_id'],episode=meta['episode'],
        stamp=meta['stamp'],width=meta['width'],height=meta['height'],
        source_frame_id=meta['frame_id'],
        capture_session_id=meta['capture_session_id'],distance_m=distance,robot_pose=[*origin.tolist(),yaw],
        surface_point=surface.tolist(),approach_target={'x':float(approach[0]),'y':float(approach[1])},
        standoff_m=float(standoff),frame_id='map',bbox=list(map(float,bbox)),
        measurement='aligned_depth_visible_surface',distance_reference='captured_robot_base_center_to_selected_visible_surface',
        crop={'parent_image_id':image_id,'roi_pixels':roi,'coordinate_reference':'original_rgb',
              'T_parent_crop':[[1,0,x0],[0,1,y0],[0,0,1]]})

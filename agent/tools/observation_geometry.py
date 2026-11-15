"""ROS-side adapters to the shared immutable RGB-D frame store."""
import numpy as np
from spatial_memory.frames import default_store, project_frame, pixel_roi


def store_observation(obs, pose=None, metadata=None):
    if metadata is None:
        raise ValueError('synchronized_frame_metadata_required')
    if (obs.episode,obs.observation_id)!=(metadata['episode'],metadata['observation_id']):
        raise ValueError('frame_reference_mismatch')
    if any((m.header.stamp.sec,m.header.stamp.nanosec)!=(metadata['stamp']['sec'],metadata['stamp']['nanosec'])
           for m in (obs.rgb,obs.depth,obs.camera_info,obs.pose)):
        raise ValueError('observation_stamp_mismatch')
    if list(obs.camera_info.k)!=metadata['camera_info']['k']:
        raise ValueError('camera_intrinsics_mismatch')
    depth=np.frombuffer(obs.depth.data,dtype='<f4').reshape(obs.depth.height,obs.depth.width)
    rgb=np.frombuffer(obs.rgb.data,dtype=np.uint8).reshape(obs.rgb.height,obs.rgb.width,3)
    return default_store().put(rgb,depth,metadata)


def observation_image_bytes(metadata):
    return (default_store().root/metadata['image_id']/metadata['resources']['rgb']['path']).read_bytes()


def projection_images(observation_id,bbox,image_id=None):
    import base64
    import cv2
    store=default_store();image_id=store.resolve(image_id,observation_id,current_only=True)
    meta,rgb,_=store.load(image_id);x0,y0,x1,y1=pixel_roi(meta,bbox)
    crop=rgb[y0:y1,x0:x1].copy();cv2.rectangle(rgb,(x0,y0),(x1,y1),(0,255,0),2)
    images=[]
    for array in (rgb,crop):
        ok,jpg=cv2.imencode('.jpg',cv2.cvtColor(array,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,85])
        if not ok:raise ValueError('image_encoding_failed')
        images.append(base64.b64encode(jpg.tobytes()).decode())
    return images


def project_observation(observation_id,bbox,standoff,image_id=None):
    store=default_store();image_id=store.resolve(image_id,observation_id,current_only=True)
    return project_frame(store,image_id,bbox,standoff)

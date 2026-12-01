"""ROS-side adapters to the shared immutable RGB-D frame store."""
import numpy as np
from spatial_memory.frames import default_store


def store_observation(obs, metadata):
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


def project_observation(observation_id, bbox, standoff, image_id=None):
    """Measure and illustrate the ROI in a single read of the captured RGB-D pair."""
    import base64
    import cv2
    from spatial_memory.frames import project_depth

    meta, rgb, depth = default_store().load(image_id, observation_id, current_only=True)
    result = project_depth(meta, depth, bbox, standoff)
    x0, y0, x1, y1 = result['crop']['roi_pixels']
    crop = rgb[y0:y1, x0:x1].copy()
    cv2.rectangle(rgb, (x0, y0), (x1, y1), (0, 255, 0), 2)
    images = []
    for array in (rgb, crop):
        ok, jpg = cv2.imencode('.jpg', cv2.cvtColor(array, cv2.COLOR_RGB2BGR),
                               [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise ValueError('image_encoding_failed')
        images.append(base64.b64encode(jpg.tobytes()).decode())
    return {**result, 'images': images, 'image_order': ['bbox_on_original', 'selected_region']}

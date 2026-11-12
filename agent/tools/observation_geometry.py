"""Keep sensor geometry for the exact RGB frame selected by the model."""
from pathlib import Path
import tempfile

import numpy as np


OBSERVATIONS = Path(tempfile.gettempdir()) / 'room-memory' / 'observations'


def store_observation(obs, pose):
    OBSERVATIONS.mkdir(parents=True, exist_ok=True)
    depth = np.frombuffer(obs.depth.data, dtype='<f4').reshape(obs.depth.height, obs.depth.width)
    rgb = np.frombuffer(obs.rgb.data, dtype=np.uint8).reshape(obs.rgb.height, obs.rgb.width, 3)
    np.savez_compressed(OBSERVATIONS / f'{obs.observation_id}.npz',
                        depth=depth, k=obs.camera_info.k, pose=pose, rgb=rgb)


def projection_images(observation_id, bbox):
    import base64
    import cv2

    with np.load(OBSERVATIONS / f'{observation_id}.npz') as frame:
        rgb = frame['rgb'].copy()
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = [round(value*scale/1000) for value, scale in zip(bbox, [w,h,w,h])]
    crop = rgb[y0:y1, x0:x1].copy()
    cv2.rectangle(rgb, (x0,y0), (x1,y1), (0,255,0), 2)
    images = []
    for array in [rgb, crop]:
        _, jpeg = cv2.imencode('.jpg', cv2.cvtColor(array, cv2.COLOR_RGB2BGR))
        images.append(base64.b64encode(jpeg.tobytes()).decode())
    return images


def project_observation(observation_id, bbox, standoff):
    from room_memory.geometry import bbox_from_1000, ground_region

    with np.load(OBSERVATIONS / f'{observation_id}.npz') as frame:
        pose = frame['pose'].tolist()
        surface = ground_region(bbox_from_1000(bbox), frame['depth'], frame['k'], pose)
    offset = np.asarray(surface[:2]) - pose[:2]
    distance = float(np.linalg.norm(offset))
    approach = np.asarray(pose[:2]) + offset * max(0., 1. - standoff / distance)
    return dict(distance_m=distance, robot_pose=pose,
                surface_point=surface, approach_target=dict(x=float(approach[0]), y=float(approach[1])),
                standoff_m=standoff, frame_id='map', observation_id=observation_id,
                bbox=bbox, measurement='aligned_depth_visible_surface',
                distance_reference='robot_base_center_to_selected_visible_surface')

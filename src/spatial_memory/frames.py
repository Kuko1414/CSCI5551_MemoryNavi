"""Cache live RGB-D frames with the camera transform at exposure time."""
import json
from pathlib import Path

import numpy as np

BASE_CAMERA_XYZ = [.12, 0., .5]
BASE_CAMERA_QUAT = [-.5, .5, -.5, .5]


def pose_matrix(position, quaternion):
    q = np.asarray(quaternion, float)
    x, y, z, w = q / np.linalg.norm(q)
    t = np.eye(4)
    t[:3, :3] = [
        [1 - 2*(y*y + z*z), 2*(x*y - z*w), 2*(x*z + y*w)],
        [2*(x*y + z*w), 1 - 2*(x*x + z*z), 2*(y*z - x*w)],
        [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x*x + y*y)],
    ]
    t[:3, 3] = position
    return t


def frame_metadata(layout, world_hash, session, episode, oid, pose, info):
    p, q = pose.pose.position, pose.pose.orientation
    position = [p.x, p.y, p.z]
    orientation = [q.x, q.y, q.z, q.w]
    transform = pose_matrix(position, orientation) @ pose_matrix(BASE_CAMERA_XYZ, BASE_CAMERA_QUAT)
    return dict(
        image_id=f"img_{session}_e{episode}_o{oid}", capture_session_id=session,
        layout_id=layout, world_sha256=world_hash, episode=episode, observation_id=oid,
        stamp=dict(sec=info.header.stamp.sec, nanosec=info.header.stamp.nanosec),
        frame_id=info.header.frame_id, width=info.width, height=info.height,
        camera_info=dict(k=list(info.k)),
        robot_pose=dict(position=position, orientation_xyzw=orientation),
        T_map_camera=transform.tolist(),
    )


def default_store():
    return FrameStore("/project/.runtime/observations")


class FrameStore:
    """Share the camera image and its depth map between ROS tool processes."""

    def __init__(self, root):
        self.root = Path(root)

    def set_active(self, layout, world_hash, session, episode):
        self.root.mkdir(parents=True, exist_ok=True)
        active = dict(capture_session_id=session, episode=episode)
        (self.root / "ACTIVE.json").write_text(json.dumps(active))

    def put(self, rgb, depth, meta):
        import cv2

        folder = self.root / meta["image_id"]
        folder.mkdir(parents=True, exist_ok=True)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        cv2.imwrite(str(folder / "rgb.jpg"), bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        np.save(folder / "depth.npy", depth)
        meta = dict(meta, resources={"rgb": {"path": "rgb.jpg"}})
        (folder / "frame.json").write_text(json.dumps(meta))
        return meta

    def load(self, image_id=None, observation_id=None, current_only=True):
        import cv2

        active = json.loads((self.root / "ACTIVE.json").read_text())
        prefix = f"img_{active['capture_session_id']}_e{active['episode']}_o"
        if image_id is None:
            image_id = prefix + str(observation_id)
        if not image_id.startswith(prefix) or not image_id[len(prefix):].isdigit():
            raise ValueError("stale_capture_scope")
        if observation_id is not None and image_id != prefix + str(observation_id):
            raise ValueError("image_reference_mismatch")
        folder = self.root / image_id
        meta = json.loads((folder / "frame.json").read_text())
        rgb = cv2.cvtColor(cv2.imread(str(folder / "rgb.jpg")), cv2.COLOR_BGR2RGB)
        return meta, rgb, np.load(folder / "depth.npy")


def project_depth(meta, depth, bbox, standoff=.60):
    """Lift the median depth in the center half of a detection into map coordinates."""
    box = np.asarray(bbox, float)
    if box.shape != (4,) or not np.all((box >= 0) & (box <= 1000)):
        raise ValueError("bbox_requires_0_to_1000")
    if min(box[2:] - box[:2]) < 10:
        raise ValueError("bbox_too_small")
    roi = np.rint(box * ([meta["width"], meta["height"]] * 2) / 1000).astype(int).tolist()
    x0, y0, x1, y1 = roi
    u, v = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = (x1 - x0) / 4, (y1 - y0) / 4
    patch = depth[int(y0 + dy):int(y1 - dy), int(x0 + dx):int(x1 - dx)]
    valid = patch[(patch > .08) & (patch < 9.5)]
    if valid.size < 8 or valid.size < .25 * patch.size:
        raise ValueError("depth_unavailable")

    k = meta["camera_info"]["k"]
    z = float(np.median(valid))
    optical = [(u - k[2]) * z / k[0], (v - k[5]) * z / k[4], z, 1.]
    surface = (np.asarray(meta["T_map_camera"]) @ optical)[:3]
    origin = np.asarray(meta["robot_pose"]["position"][:2])
    offset = surface[:2] - origin
    distance = float(np.linalg.norm(offset))
    approach = origin + offset * max(0., 1. - standoff / distance) if distance else origin
    x, y, z, w = meta["robot_pose"]["orientation_xyzw"]
    yaw = float(np.arctan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z)))
    return dict(image_id=meta["image_id"], observation_id=meta["observation_id"],
                frame_id="map", robot_pose=[*origin.tolist(), yaw], distance_m=distance,
                surface_point=surface.tolist(), crop={"roi_pixels": roi}, bbox=bbox,
                approach_target={"x": float(approach[0]), "y": float(approach[1])})

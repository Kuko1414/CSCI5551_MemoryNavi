"""Publish compressed RGB-D and capture geometry from one simulator sample."""
import json
import math

import cv2
import numpy as np


def encode_rgbd(rgb, depth):
    """Return same-size JPEG and a raw 16-bit PNG containing millimetres."""
    millimetres = np.zeros(depth.shape, dtype=np.uint16)
    valid = np.isfinite(depth) & (depth > 0) & (depth <= 65.535)
    millimetres[valid] = np.rint(depth[valid].astype(np.float64) * 1000).astype(np.uint16)
    ok_rgb, jpeg = cv2.imencode('.jpg', cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
                              [cv2.IMWRITE_JPEG_QUALITY, 85])
    ok_depth, png = cv2.imencode('.png', millimetres, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not (ok_rgb and ok_depth):
        raise RuntimeError('rgbd_encoding_failed')
    return jpeg.tobytes(), png.tobytes()


def capture_metadata(layout, episode, observation_id, pose, info):
    """Compose the camera optical transform with the captured base pose."""
    p, q = pose.pose.position, pose.pose.orientation
    yaw = math.atan2(2 * (q.w*q.z + q.x*q.y), 1 - 2 * (q.y*q.y + q.z*q.z))
    # base_link -> optical is [-.5, .5, -.5, .5], and translation [.12, 0, .5].
    camera_q = [(-q.w+q.x-q.y-q.z)/2, (q.w+q.y+q.x-q.z)/2,
                (-q.w+q.z+q.x+q.y)/2, (q.w+q.x-q.y+q.z)/2]
    stamp = dict(sec=info.header.stamp.sec, nanosec=info.header.stamp.nanosec)
    return dict(image_id=f'{layout}:{episode}:{stamp["sec"]}.{stamp["nanosec"]:09d}',
                layout=layout, episode=episode, observation_id=observation_id,
                stamp=stamp, frame_id=info.header.frame_id, width=info.width, height=info.height,
                rgb_format='jpeg', depth_format='png', depth_encoding='16UC1', depth_unit_m=.001,
                invalid_depth=0, camera_k=list(info.k),
                pose=dict(frame_id=pose.header.frame_id, position=[p.x, p.y, p.z],
                          orientation=[q.x, q.y, q.z, q.w]),
                map_to_camera=dict(parent_frame=pose.header.frame_id, child_frame=info.header.frame_id,
                                   translation=[p.x+.12*math.cos(yaw), p.y+.12*math.sin(yaw), p.z+.5],
                                   rotation=camera_q))


class RgbdPublisher:
    def __init__(self, node, qos):
        from sensor_msgs.msg import CompressedImage
        from std_msgs.msg import String
        self.image_type, self.string_type = CompressedImage, String
        self.rgb = node.create_publisher(CompressedImage, '/camera/image_raw/compressed', qos)
        self.depth = node.create_publisher(CompressedImage, '/camera/depth/compressed', qos)
        self.info = node.create_publisher(String, '/camera/frame_info', qos)

    def publish(self, rgb, depth, pose, info, layout, episode, observation_id):
        jpeg, png = encode_rgbd(rgb, depth)
        for publisher, data, encoding in [(self.rgb, jpeg, 'jpeg'), (self.depth, png, 'png')]:
            message = self.image_type()
            message.header = info.header
            message.format, message.data = encoding, data
            publisher.publish(message)
        metadata = capture_metadata(layout, episode, observation_id, pose, info)
        self.info.publish(self.string_type(data=json.dumps(metadata, allow_nan=False)))

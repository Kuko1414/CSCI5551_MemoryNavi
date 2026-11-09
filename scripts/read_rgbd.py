#!/usr/bin/env python3
"""Subscribe to one matching compressed RGB/depth/metadata triplet in ROS."""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage, CameraInfo
from std_msgs.msg import String


def key(stamp):
    return stamp.sec, stamp.nanosec


class Reader(Node):
    def __init__(self):
        super().__init__('rgbd_reader')
        self.frames = {}
        self.result = None
        for kind, topic in [('rgb', '/camera/image_raw/compressed'), ('depth', '/camera/depth/compressed')]:
            self.create_subscription(CompressedImage, topic,
                                     lambda msg, k=kind: self.put(key(msg.header.stamp), k, msg),
                                     qos_profile_sensor_data)
        self.create_subscription(CameraInfo, '/camera/camera_info',
                                 lambda msg: self.put(key(msg.header.stamp), 'camera_info', msg),
                                 qos_profile_sensor_data)
        self.create_subscription(String, '/camera/frame_info', self.metadata, qos_profile_sensor_data)

    def metadata(self, msg):
        info = json.loads(msg.data)
        self.put((info['stamp']['sec'], info['stamp']['nanosec']), 'metadata', info)

    def put(self, stamp, kind, value):
        frame = self.frames.setdefault(stamp, {})
        frame[kind] = value
        if len(frame) == 4:
            self.result = frame
        while len(self.frames) > 30:
            del self.frames[next(iter(self.frames))]


def decode(frame):
    rgb = cv2.imdecode(np.frombuffer(bytes(frame['rgb'].data), np.uint8), cv2.IMREAD_COLOR)
    depth_mm = cv2.imdecode(np.frombuffer(bytes(frame['depth'].data), np.uint8), cv2.IMREAD_UNCHANGED)
    depth_m = depth_mm.astype(np.float32)*.001
    depth_m[depth_mm == 0] = np.nan
    return rgb, depth_mm, depth_m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('/project/results/rgbd_sample'))
    args = parser.parse_args()
    rclpy.init()
    node = Reader()
    try:
        deadline = time.monotonic()+30
        while node.result is None and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.1)
        if node.result is None:
            raise TimeoutError('No matching RGB/depth/CameraInfo/frame_info sample')
        frame = node.result
        rgb, depth_mm, depth_m = decode(frame)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output/'rgb.jpg').write_bytes(bytes(frame['rgb'].data))
        (args.output/'depth_mm.png').write_bytes(bytes(frame['depth'].data))
        (args.output/'frame_info.json').write_text(json.dumps(frame['metadata'], indent=2)+'\n')
        report = dict(image_id=frame['metadata']['image_id'], rgb_shape=rgb.shape,
                      depth_shape=depth_mm.shape, depth_dtype=str(depth_mm.dtype),
                      rgb_bytes=len(frame['rgb'].data), depth_bytes=len(frame['depth'].data),
                      finite_depth_fraction=float(np.isfinite(depth_m).mean()),
                      camera_info_stamp=key(frame['camera_info'].header.stamp))
        print(json.dumps(report))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()

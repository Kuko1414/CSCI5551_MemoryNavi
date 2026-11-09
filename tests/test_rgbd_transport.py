"""Round-trip depth and capture transform checks run in the ROS/OpenCV container."""
from types import SimpleNamespace as S
import math

import numpy as np
import pytest
cv2 = pytest.importorskip('cv2')
from room_memory.rgbd_transport import capture_metadata, encode_rgbd


def test_compressed_pair_preserves_size_and_metric_depth():
    rgb = np.zeros((480, 640, 3), dtype=np.uint8)
    rgb[180:300, 240:400, 0] = 255
    depth = np.linspace(.05, 9.99, 480*640, dtype=np.float32).reshape(480, 640)
    depth[0, :3] = [0, np.nan, np.inf]
    jpeg, png = encode_rgbd(rgb, depth)
    decoded = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert decoded.shape == depth.shape and decoded.dtype == np.uint16
    assert cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR).shape == rgb.shape
    valid = np.isfinite(depth) & (depth > 0)
    assert np.max(np.abs(decoded[valid]*.001-depth[valid])) < .001
    assert list(decoded[0, :3]) == [0, 0, 0]


def test_capture_transform_uses_the_captured_heading_and_stamp():
    q = S(x=0., y=0., z=math.sin(math.pi/4), w=math.cos(math.pi/4))
    pose = S(header=S(frame_id='map'), pose=S(position=S(x=1., y=2., z=.1), orientation=q))
    info = S(header=S(stamp=S(sec=12, nanosec=160000000), frame_id='camera_optical_frame'),
             width=640, height=480, k=[400., 0., 320., 0., 400., 240., 0., 0., 1.])
    meta = capture_metadata('layout_a', 2, 7, pose, info)
    assert meta['image_id'] == 'layout_a:2:12.160000000'
    assert meta['map_to_camera']['translation'] == pytest.approx([1., 2.12, .6])
    x,y,z,w = meta['map_to_camera']['rotation']
    assert x*x+y*y+z*z+w*w == pytest.approx(1.)
    # Optical +Z points along map +Y when the captured robot heading is 90 degrees.
    assert [2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y)] == pytest.approx([0., 1., 0.])

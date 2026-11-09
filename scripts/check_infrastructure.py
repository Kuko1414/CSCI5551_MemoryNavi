#!/usr/bin/env python3
"""Record real ROS/Webots infrastructure checks; preserve each attempted case.

Safety cases require project.py --test-obstacles and use real collidable Webots
Solids. They do not replace LaserScan with synthetic data.
"""
import argparse
import json
import math
import time
import uuid
from pathlib import Path

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from sensor_msgs.msg import Image
from std_msgs.msg import String
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from room_memory_interfaces.msg import RelativeGoal
from room_memory.ros_client import RosClient, pose_xyyaw
from read_rgbd import Reader, decode, key


def wait_for(predicate, timeout=20., description='condition'):
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.03)
    raise TimeoutError(description)


class Probe(RosClient):
    def __init__(self, folder):
        self.robot_state = {}
        self.truth = {}
        self.fixture_state = {}
        self.raw_depth = {}
        self.final_velocity = (0., 0.)
        self.events = []
        self.folder = folder
        self.file = (folder/'events.jsonl').open('w')
        self.t0 = time.monotonic()
        super().__init__('infrastructure_probe')
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(String, '/robot/state', self.robot, latched)
        self.create_subscription(String, '/evaluation/telemetry', self.telemetry, 10)
        self.create_subscription(String, '/test/fixture_state', self.fixture_ack, 10)
        self.create_subscription(String, '/safety/state', lambda msg: self.log('safety', json.loads(msg.data)), latched)
        self.create_subscription(Twist, '/cmd_vel', self.velocity, 10)
        self.create_subscription(Image, '/camera/depth', self.depth, qos_profile_sensor_data)
        self.goal_pub = self.create_publisher(RelativeGoal, '/robot/relative_goal', 10)
        self.fixture_pub = self.create_publisher(String, '/test/fixture_command', 10)

    def log(self, kind, data):
        row = dict(wall_seconds=time.monotonic()-self.t0, kind=kind, data=data)
        self.events.append(row)
        self.file.write(json.dumps(row)+'\n')

    def robot(self, msg):
        self.robot_state = json.loads(msg.data)
        self.log('robot', self.robot_state)

    def telemetry(self, msg):
        self.truth = json.loads(msg.data)
        self.log('telemetry', self.truth)

    def velocity(self, msg):
        self.final_velocity = (msg.linear.x, msg.angular.z)
        self.log('cmd_vel', dict(linear=msg.linear.x, angular=msg.angular.z))

    def fixture_ack(self, msg):
        self.fixture_state = json.loads(msg.data)

    def depth(self, msg):
        self.raw_depth[key(msg.header.stamp)] = msg
        while len(self.raw_depth) > 20:
            del self.raw_depth[next(iter(self.raw_depth))]

    def fixture(self, **fields):
        command_id = uuid.uuid4().hex
        self.fixture_pub.publish(String(data=json.dumps(dict(command_id=command_id, **fields))))
        wait_for(lambda: self.fixture_state.get('command_id') == command_id, 10., 'test fixture acknowledgement')

    def scene(self, walls=()):
        self.stop(True)
        self.fixture(obstacles=[], scan_enabled=True)
        self.reset([2., 2., 0.])
        self.fixture(obstacles=list(walls))
        time.sleep(.3)
        self.set_motion(True)

    def ready(self):
        wait_for(lambda: self.safety.get('motion_allowed') and not self.safety.get('nominal_enabled'),
                 30., 'ready for a new motion')

    def submit(self, distance, angle):
        command_id = uuid.uuid4().hex
        self.goal_pub.publish(RelativeGoal(command_id=command_id, distance_m=float(distance), yaw_deg=float(angle)))
        wait_for(lambda: self.robot_state.get('last_request', {}) and
                 self.robot_state['last_request']['command_id'] == command_id, 10., 'relative goal acknowledgement')
        return command_id

    def move(self, distance, angle):
        self.ready()
        command_id = self.submit(distance, angle)
        assert self.robot_state['last_request']['status'] == 'accepted', self.robot_state
        wait_for(lambda: self.robot_state.get('command_id') == command_id and
                 self.robot_state.get('status') in ('completed', 'failed', 'interrupted', 'rejected'),
                 130., 'relative motion completion')
        result = dict(self.robot_state)
        assert result['status'] == 'completed', result
        return result

    def no_contact(self):
        assert self.truth.get('contact_count') == 0, self.truth


def wall(x, y, sx=.08, sy=.8):
    return dict(x=x, y=y, sx=sx, sy=sy)


def sensors(probe):
    reader = Reader()
    probe._runner_executor.add_node(reader)
    try:
        wait_for(lambda: reader.result is not None, 30., 'compressed RGB-D sample')
        frame = reader.result
        stamp = key(frame['depth'].header.stamp)
        wait_for(lambda: stamp in probe.raw_depth, 5., 'matching raw depth')
        rgb, depth_mm, depth_m = decode(frame)
        raw = probe.raw_depth[stamp]
        source = np.frombuffer(raw.data, dtype='<f4').reshape(raw.height, raw.width)
        valid = np.isfinite(source) & (source > 0) & (source <= 65.535)
        error = float(np.max(np.abs(source[valid]-depth_m[valid])))
        assert rgb.shape == (480, 640, 3) and depth_mm.shape == (480, 640)
        assert depth_mm.dtype == np.uint16 and error <= .001
        assert key(frame['rgb'].header.stamp) == stamp == key(frame['camera_info'].header.stamp)
        meta = frame['metadata']
        assert (meta['stamp']['sec'], meta['stamp']['nanosec']) == stamp
        assert list(frame['camera_info'].k) == meta['camera_k']
        publishers = [p.node_name for p in probe.get_publishers_info_by_topic('/cmd_vel')]
        assert publishers == ['apf_controller'], publishers
        (probe.folder/'rgb.jpg').write_bytes(bytes(frame['rgb'].data))
        (probe.folder/'depth_mm.png').write_bytes(bytes(frame['depth'].data))
        (probe.folder/'frame_info.json').write_text(json.dumps(meta, indent=2)+'\n')
        return dict(max_depth_error_m=error, image_id=meta['image_id'], publishers=publishers,
                    rgb_bytes=len(frame['rgb'].data), depth_bytes=len(frame['depth'].data))
    finally:
        probe._runner_executor.remove_node(reader)
        reader.destroy_node()


def motion(probe):
    probe.scene()
    results = [probe.move(.4, 0), probe.move(0, 60), probe.move(.3, 30)]
    for row in results:
        p, g = row['pose'], row['goal_pose']
        assert math.hypot(p['x']-g[0], p['y']-g[1]) <= .15, row
        assert abs(math.atan2(math.sin(p['yaw']-g[2]), math.cos(p['yaw']-g[2]))) <= .18, row
        assert abs(row['velocity']['linear']) <= .025 and abs(row['velocity']['angular']) <= .08, row
    probe.no_contact()
    return dict(motions=results)


def front_appears(probe):
    probe.scene()
    probe.ready()
    command_id = probe.submit(.8, 0.)
    wait_for(lambda: probe.truth.get('pose', [0])[0] > 2.07, 30., 'forward physical movement')
    p = pose_xyyaw(probe.observe().pose)
    probe.fixture(obstacles=[wall(p[0]+.54, p[1])])
    wait_for(lambda: probe.safety.get('mode') == 'repelling', 10., 'front obstacle trigger')
    trigger = dict(probe.safety)
    rejected = probe.submit(.5, 0)
    assert probe.robot_state['last_request']['status'] == 'rejected', probe.robot_state
    for _ in range(10):
        msg = Twist(); msg.linear.x = .25
        probe.zero.publish(msg)
        time.sleep(.05)
    wait_for(lambda: probe.safety.get('motion_allowed') and not probe.safety.get('recovering'), 35., 'APF release clearance')
    final = pose_xyyaw(probe.observe().pose)
    assert final[0] < p[0]-.08, (p, final)
    assert not probe.safety['nominal_enabled']
    probe.no_contact()
    return dict(command_id=command_id, rejected_command=rejected, trigger=trigger,
                release=dict(probe.safety), start_pose=p, final_pose=final)


def opposing_obstacles(probe):
    probe.scene([wall(2.54, 2.), wall(1.38, 2.)])
    wait_for(lambda: probe.safety.get('mode') == 'blocked', 30., 'blocked between front/rear obstacles')
    p = pose_xyyaw(probe.observe().pose)
    assert 1.90 < p[0] <= 2.01, p
    assert probe.safety['recovering'] and not probe.safety['motion_allowed']
    probe.no_contact()
    return dict(pose=p, safety=dict(probe.safety))


def side_or_corner(probe, corner=False):
    obstacles = [wall(2., 2.54, .8, .08)]
    if corner:
        obstacles.append(wall(2.54, 2.))
    probe.scene(obstacles)
    wait_for(lambda: probe.safety.get('mode') in ('repelling', 'blocked'), 10., 'side/corner trigger')
    wait_for(lambda: probe.safety.get('motion_allowed'), 60., 'side/corner escape')
    probe.no_contact()
    return dict(pose=pose_xyyaw(probe.observe().pose), safety=dict(probe.safety))


def narrow_passage(probe):
    probe.scene([wall(2., 2.50, 2., .08), wall(2., 1.50, 2., .08)])
    wait_for(lambda: probe.safety.get('mode') == 'blocked' or probe.safety.get('motion_allowed'),
             45., 'narrow passage escape or blocked')
    before = pose_xyyaw(probe.observe().pose)
    time.sleep(.6)
    after = pose_xyyaw(probe.observe().pose)
    assert math.dist(before[:2], after[:2]) < .01
    assert (probe.safety['mode'] == 'blocked' or probe.safety['min_clearance_m'] >= .4)
    probe.no_contact()
    return dict(before=before, after=after, safety=dict(probe.safety))


def emergency(probe):
    probe.scene([wall(2.54, 2.)])
    wait_for(lambda: probe.safety.get('mode') == 'repelling', 10., 'APF active before estop')
    probe.stop(True)
    before = pose_xyyaw(probe.observe().pose)
    for _ in range(12):
        msg = Twist(); msg.linear.x = .25
        probe.zero.publish(msg)
        time.sleep(.05)
    rejected = probe.submit(.3, 0)
    assert probe.robot_state['last_request']['status'] == 'rejected'
    after = pose_xyyaw(probe.observe().pose)
    assert probe.safety['mode'] == 'estop' and probe.final_velocity == (0., 0.)
    assert math.dist(before[:2], after[:2]) < .01
    probe.no_contact()
    probe.set_motion(True)
    wait_for(lambda: probe.safety.get('motion_allowed'), 35., 'escape after explicit estop release')
    return dict(before=before, after=after, rejected_command=rejected, after_enable=dict(probe.safety))


def scan_loss(probe):
    probe.scene()
    probe.ready()
    probe.submit(.8, 0)
    wait_for(lambda: probe.truth.get('pose', [0])[0] > 2.07, 30., 'movement before scan pause')
    probe.fixture(scan_enabled=False)
    wait_for(lambda: probe.safety.get('mode') == 'stale_scan', 5., 'scan timeout')
    time.sleep(.3)
    before = pose_xyyaw(probe.observe().pose)
    for _ in range(10):
        msg = Twist(); msg.linear.x = .25
        probe.zero.publish(msg)
        time.sleep(.05)
    after = pose_xyyaw(probe.observe().pose)
    assert math.dist(before[:2], after[:2]) < .01 and probe.final_velocity == (0., 0.), (before, after, probe.final_velocity)
    probe.fixture(scan_enabled=True)
    wait_for(lambda: probe.safety.get('motion_allowed'), 10., 'scan restored')
    assert not probe.safety['nominal_enabled']
    probe.no_contact()
    return dict(before=before, after=after, restored=dict(probe.safety))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=['sensors', 'motion', 'safety', 'all'], default='all')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rclpy.init()
    probe = Probe(args.output)
    report = dict(scope='real Layout A Webots with optional explicit test-only Solid fixtures', cases=[])
    cases = []
    if args.phase in ('sensors', 'all'): cases.append(('sensors', sensors))
    if args.phase in ('motion', 'all'): cases.append(('relative_motion', motion))
    if args.phase in ('safety', 'all'):
        cases += [('front_appears', front_appears), ('front_and_rear', opposing_obstacles),
                  ('side_wall', side_or_corner), ('corner', lambda p: side_or_corner(p, True)),
                  ('narrow_passage', narrow_passage), ('manual_estop', emergency), ('scan_loss', scan_loss)]
    try:
        wait_for(lambda: probe.safety and probe.truth, 30., 'live simulation data')
        for name, function in cases:
            start = time.monotonic()
            try:
                details = function(probe)
                result = dict(name=name, passed=True, details=details)
            except Exception as exc:
                result = dict(name=name, passed=False, error=str(exc), safety=probe.safety, robot=probe.robot_state)
            result['wall_seconds'] = time.monotonic()-start
            report['cases'].append(result)
            (args.output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
            print(json.dumps(result), flush=True)
    finally:
        try:
            probe.stop(True)
            if args.phase != 'sensors': probe.fixture(obstacles=[], scan_enabled=True)
        finally:
            probe.close()
            probe.file.close()
            rclpy.shutdown()
    if not all(row['passed'] for row in report['cases']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()

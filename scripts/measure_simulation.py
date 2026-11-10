#!/usr/bin/env python3
"""Measure a running ROS/Webots stack using wall time and live sensor stamps."""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import rclpy
from lifecycle_msgs.srv import GetState
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Image, LaserScan
from room_memory_interfaces.srv import Observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--output', default='/project/results/docker/sample.json')
    args = parser.parse_args()
    rclpy.init()
    node = Node('docker_simulation_probe')
    samples = {name: [] for name in ('clock', 'odom', 'rgb', 'depth', 'scan')}
    velocities = []

    def record(name, stamp):
        samples[name].append((time.monotonic(), stamp.sec + stamp.nanosec / 1e9))

    def odom(message):
        record('odom', message.header.stamp)
        velocities.append([message.twist.twist.linear.x, message.twist.twist.angular.z])

    subscriptions = [
        node.create_subscription(Clock, '/clock', lambda m: record('clock', m.clock), 100),
        node.create_subscription(Odometry, '/odom', odom, 100),
        node.create_subscription(Image, '/camera/image_raw', lambda m: record('rgb', m.header.stamp), qos_profile_sensor_data),
        node.create_subscription(Image, '/camera/depth', lambda m: record('depth', m.header.stamp), qos_profile_sensor_data),
        node.create_subscription(LaserScan, '/scan', lambda m: record('scan', m.header.stamp), qos_profile_sensor_data),
    ]
    start = time.monotonic()
    while time.monotonic() - start < 3:
        rclpy.spin_once(node, timeout_sec=.05)
    for rows in samples.values():
        rows.clear()
    velocities.clear()
    report = {'utc_started': datetime.now(timezone.utc).isoformat(), 'topics': {}}
    start = time.monotonic()
    while time.monotonic() - start < args.seconds:
        rclpy.spin_once(node, timeout_sec=.05)
    report['wall_window_seconds'] = time.monotonic() - start
    for name, rows in samples.items():
        item = {'received_messages': len(rows)}
        if len(rows) > 1:
            wall_span = rows[-1][0] - rows[0][0]
            sim_span = rows[-1][1] - rows[0][1]
            intervals = np.diff([r[0] for r in rows])
            item.update(wall_span_s=wall_span, sim_span_s=sim_span,
                        real_time_factor=sim_span / wall_span,
                        received_hz=(len(rows) - 1) / wall_span,
                        unique_stamps=len(set(r[1] for r in rows)),
                        wall_interval_p50_s=float(np.percentile(intervals, 50)),
                        wall_interval_p95_s=float(np.percentile(intervals, 95)),
                        wall_interval_max_s=float(max(intervals)))
        report['topics'][name] = item
    report['max_abs_odom_velocity'] = np.max(np.abs(velocities), axis=0).tolist() if velocities else None
    report['observe'] = []
    client = node.create_client(Observation, '/observe')
    report['observe_available'] = client.wait_for_service(timeout_sec=15.)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if report['observe_available']:
        for _ in range(3):
            start = time.monotonic()
            future = client.call_async(Observation.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=10.)
            item = {'wall_seconds': time.monotonic() - start, 'completed': future.done()}
            if future.done():
                obs = future.result()
                item.update(ready=obs.ready, observation_id=obs.observation_id,
                            pose=[obs.pose.pose.position.x, obs.pose.pose.position.y],
                            rgb_size=[obs.rgb.width, obs.rgb.height],
                            rgb_bytes=len(obs.rgb.data), depth_bytes=len(obs.depth.data))
                if obs.ready:
                    rgb = np.frombuffer(obs.rgb.data, dtype=np.uint8).reshape(obs.rgb.height, obs.rgb.width, 3)
                    depth = np.frombuffer(obs.depth.data, dtype='<f4')
                    item.update(rgb_std=float(rgb.std()), depth_finite_fraction=float(np.isfinite(depth).mean()))
                    cv2.imwrite(str(output.with_suffix('.png')), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            report['observe'].append(item)
    state = node.create_client(GetState, '/bt_navigator/get_state')
    report['nav2_service_available'] = state.wait_for_service(timeout_sec=10.)
    if report['nav2_service_available']:
        future = state.call_async(GetState.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=10.)
        if future.done():
            report['nav2_state'] = future.result().current_state.label
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()

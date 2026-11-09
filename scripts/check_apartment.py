#!/usr/bin/env python3
"""Qualify the unchanged official apartment using real sensors and motion."""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import rclpy
from sensor_msgs.msg import LaserScan
from rclpy.qos import qos_profile_sensor_data
from room_memory.ros_client import pose_xyyaw
from check_infrastructure import Probe, wait_for, sensors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    root = Path('/project')
    scene = json.loads((root/'assets/scenes/complete_apartment.json').read_text())
    geometry = json.loads((root/'assets/maps/complete_apartment.geometry.json').read_text())
    report = dict(scope='Official R2025a complete_apartment, unchanged environment and doors; no injected obstacles',
                  world_sha256=scene['world_sha256'],upstream_sha256=scene['upstream_sha256'],
                  collision_shapes=geometry['collision_shapes'],unsupported=geometry['unsupported_bounding_types'],cases=[])
    rclpy.init()
    probe = Probe(args.output)
    scan = []
    probe.create_subscription(LaserScan,'/scan',lambda msg:scan.append(msg) if not scan else scan.__setitem__(0,msg),qos_profile_sensor_data)

    def record(name, function):
        started=time.monotonic()
        try: row=dict(name=name,passed=True,details=function())
        except Exception as exc: row=dict(name=name,passed=False,error=str(exc),safety=probe.safety,robot=probe.robot_state)
        row['wall_seconds']=time.monotonic()-started
        report['cases'].append(row)
        (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(row),flush=True)
        return row['passed']

    def reset():
        probe.stop(True)
        probe.reset(scene['start'])
        time.sleep(.3)
        probe.set_motion(True)
        probe.ready()

    def relative_motion():
        reset()
        motions=[probe.move(.4,0),probe.move(0,60),probe.move(0,-60)]
        probe.no_contact()
        return dict(motions=motions)

    def actual_obstacle_escape():
        reset()
        probe.stop(True)
        pose=pose_xyyaw(probe.observe().pose)
        msg=scan[0]
        ranges=np.asarray(msg.ranges)
        valid=np.isfinite(ranges)&(ranges>msg.range_min)&(ranges<msg.range_max)
        index=int(np.argmin(np.where(valid,ranges,np.inf)))
        distance=float(ranges[index])
        angle=pose[2]+msg.angle_min+index*msg.angle_increment
        travel=distance-.50
        assert travel>0,(distance,pose)
        near=[pose[0]+travel*math.cos(angle),pose[1]+travel*math.sin(angle),pose[2]]
        probe.reset(near)
        wait_for(lambda: probe.safety.get('min_clearance_m') is not None and
                 probe.safety['min_clearance_m']<.30,10.,'measured close surface')
        clearance_before=probe.safety['min_clearance_m']
        probe.set_motion(True)
        wait_for(lambda: probe.safety.get('mode')=='repelling',10.,'actual furniture APF trigger')
        probe.stop(True)
        before=pose_xyyaw(probe.observe().pose)
        time.sleep(.6)
        after=pose_xyyaw(probe.observe().pose)
        assert math.dist(before[:2],after[:2])<.01 and probe.safety['estop'],(before,after)
        probe.set_motion(True)
        wait_for(lambda: probe.safety.get('motion_allowed'),60.,'APF release from actual furniture')
        probe.no_contact()
        return dict(initial_pose=pose,near_pose=near,initial_scan_range_m=distance,
                    trigger_clearance_m=clearance_before,final_safety=dict(probe.safety),
                    final_pose=pose_xyyaw(probe.observe().pose),estop_drift_m=math.dist(before[:2],after[:2]))

    try:
        wait_for(lambda: probe.safety and probe.truth and scan,30.,'official apartment live data')
        assert not geometry['unsupported_bounding_types']
        record('official_rgbd',lambda:sensors(probe))
        record('official_relative_motion',relative_motion)
        record('actual_furniture_apf_and_estop',actual_obstacle_escape)
    finally:
        probe.stop(True)
        probe.reset(scene['start'])
        probe.set_motion(True)
        probe.close();probe.file.close();rclpy.shutdown()
    if not all(row['passed'] for row in report['cases']): raise SystemExit(1)


if __name__=='__main__':main()

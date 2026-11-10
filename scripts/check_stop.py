#!/usr/bin/env python3
"""Exercise cancellation and a delayed command against the real simulator latch."""
import json,math,time
from pathlib import Path
import rclpy
from geometry_msgs.msg import Twist
from std_msgs.msg import String
from room_memory.ros_client import RosClient,OperationCancelled,pose_xyyaw

rclpy.init();io=RosClient('stop_probe');samples=[]
io.create_subscription(String,'/evaluation/telemetry',lambda m:samples.append(json.loads(m.data)),10)
try:
    io.reset([-8.,-4.,0.]);start=time.monotonic();cancelled=False
    try:io.navigate([-6.,-4.,0.],30.,lambda:time.monotonic()-start>1.5)
    except OperationCancelled:cancelled=True
    time.sleep(.6);before=pose_xyyaw(io.observe().pose)
    late=Twist();late.linear.x=.25
    for _ in range(10):io.zero.publish(late);time.sleep(.1)
    after=pose_xyyaw(io.observe().pose);io.stop()
    report={'cancelled':cancelled,'movement_observed':any(t['speed']>.03 for t in samples),
            'late_command_drift_m':math.dist(before[:2],after[:2]),
            'terminal_speed':samples[-1]['speed'],'contact_count':max(t['contact_count'] for t in samples),
            'scope':'live Layout B; latch remains disabled after action cancellation'}
    report['pass']=bool(cancelled and report['movement_observed'] and report['late_command_drift_m']<.005 and report['terminal_speed']<.025 and report['contact_count']==0)
    out=Path('/project/results/safety');out.mkdir(parents=True,exist_ok=True)
    (out/'stop_and_late_command.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
    if not report['pass']:raise SystemExit(1)
finally:io.stop();io.close();rclpy.shutdown()

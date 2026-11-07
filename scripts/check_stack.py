#!/usr/bin/env python3
"""Record live simulator sensor evidence without moving the robot."""
import json,time
from pathlib import Path
import cv2,numpy as np,rclpy
from rclpy.node import Node
from room_memory_interfaces.srv import Observation
from std_msgs.msg import String

rclpy.init();n=Node('stack_probe');truth=[]
n.create_subscription(String,'/evaluation/telemetry',lambda m:truth.append(json.loads(m.data)),10)
c=n.create_client(Observation,'/observe')
if not c.wait_for_service(timeout_sec=15):raise SystemExit('observation service missing')
deadline=time.monotonic()+15;o=None
while time.monotonic()<deadline:
    f=c.call_async(Observation.Request());rclpy.spin_until_future_complete(n,f,timeout_sec=5)
    o=f.result()
    if o is not None and o.ready:break
    rclpy.spin_once(n,timeout_sec=.1)
else:raise SystemExit('observation unavailable')
end=time.monotonic()+1
while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
rgb=np.frombuffer(o.rgb.data,dtype=np.uint8).reshape(o.rgb.height,o.rgb.width,3)
depth=np.frombuffer(o.depth.data,dtype='<f4').reshape(o.depth.height,o.depth.width)
out=Path('/project/results/bringup');out.mkdir(parents=True,exist_ok=True)
cv2.imwrite(str(out/'camera.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
report=dict(episode=o.episode,observation_id=o.observation_id,shape=list(rgb.shape),
            rgb_std=float(rgb.std()),depth_finite_fraction=float(np.isfinite(depth).mean()),
            pose=[o.pose.pose.position.x,o.pose.pose.position.y,o.pose.pose.position.z],
            truth=truth[-1] if truth else None)
(out/'sensors.json').write_text(json.dumps(report,indent=2)+'\n')
assert report['rgb_std']>5 and report['depth_finite_fraction']>.05 and report['truth'] is not None,report
print(json.dumps(report));n.destroy_node();rclpy.shutdown()

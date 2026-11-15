#!/usr/bin/env python3
"""Record evaluator-only live truth, status and final velocity."""
import argparse,json,time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile,DurabilityPolicy
from std_msgs.msg import String
from geometry_msgs.msg import Twist


def memory_sample():
    fields={line.split(':')[0]:int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines()
            if line.startswith(('MemTotal:','MemAvailable:'))}
    return {'scope':'whole_host_system_memory_not_model_vram','total_bytes':fields['MemTotal'],
            'available_bytes':fields['MemAvailable'],'used_bytes':fields['MemTotal']-fields['MemAvailable']}


def main():
    p=argparse.ArgumentParser();p.add_argument('output');a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    rclpy.init();node=Node('research_recorder');start=time.monotonic();stream=(out/'telemetry.jsonl').open('w');latest={}
    def record(kind,value):
        latest[kind]=value;stream.write(json.dumps({'kind':kind,'elapsed_wall_seconds':time.monotonic()-start,'data':value})+'\n');stream.flush()
        tmp=out/'latest.tmp';tmp.write_text(json.dumps(latest));tmp.replace(out/'latest.json')
    node.create_subscription(String,'/evaluation/scene_truth',lambda m:record('truth',json.loads(m.data)),20)
    node.create_subscription(String,'/evaluation/state',lambda m:record('state',json.loads(m.data)),QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(Twist,'/cmd_vel',lambda m:record('cmd_vel',{'linear':m.linear.x,'angular':m.angular.z}),10)
    # Wall timer continues while simulation is paused; GB10 uses unified memory.
    from rclpy.clock import Clock,ClockType
    node.create_timer(1.,lambda:record('resources',memory_sample()),clock=Clock(clock_type=ClockType.STEADY_TIME))
    try:rclpy.spin(node)
    finally:stream.close();node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()

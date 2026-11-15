"""Operator-side ROS subprocess transport, independent of the agent's tools."""
import json,subprocess


class RosIO:
    def __init__(self,container='csci5551-room-memory',entrypoint='/usr/local/bin/room-memory-entrypoint',geometry=None):
        self.container=container;self.entrypoint=entrypoint;self.geometry=geometry
    def command(self,script,*args):return ['docker','exec','-i',self.container,self.entrypoint,'python3',script,*args]
    def call(self,payload,timeout=None):
        args=self.command('/project/scripts/robot_geometry.py')
        if self.geometry:args+=['--geometry',self.geometry]
        limit=timeout or max(45,payload.get('wall_timeout_s',0)+15,payload.get('timeout_s',0)+20)
        process=subprocess.run(args,input=json.dumps(payload),text=True,capture_output=True,timeout=limit)
        if process.returncode:raise RuntimeError('ros_process_failed:'+process.stderr[-2000:])
        return json.loads(process.stdout)
    def stop(self):return self.call({'operation':'stop'},timeout=20)

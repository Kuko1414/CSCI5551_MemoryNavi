"""Operator-side ROS subprocess transport, independent of the agent's tools."""
import json,os,subprocess


class RosIO:
    def __init__(self,container='csci5551-room-memory',entrypoint=None,geometry=None,runtime=None):
        self.runtime=runtime or os.getenv('ROBOT_RUNTIME','docker')
        if self.runtime not in ('docker','local'):raise ValueError('unsupported_evaluation_runtime')
        self.container=container
        self.entrypoint=entrypoint or os.getenv(
            'ROBOT_ROS_ENTRYPOINT' if self.runtime=='local' else 'ROBOT_DOCKER_ENTRYPOINT',
            '/usr/local/bin/sim-entrypoint.sh' if self.runtime=='local' else '/usr/local/bin/room-memory-entrypoint')
        self.geometry=geometry
    def command(self,script,*args):
        command=[self.entrypoint,'python3',script,*args]
        return command if self.runtime=='local' else ['docker','exec','-i',self.container,*command]
    def call(self,payload,timeout=None):
        args=self.command('/project/scripts/robot_geometry.py')
        if self.geometry:args+=['--geometry',self.geometry]
        limit=timeout or max(45,payload.get('wall_timeout_s',0)+15,payload.get('timeout_s',0)+20)
        process=subprocess.run(args,input=json.dumps(payload),text=True,capture_output=True,timeout=limit)
        if process.returncode:raise RuntimeError('ros_process_failed:'+process.stderr[-2000:])
        return json.loads(process.stdout)
    def stop(self):return self.call({'operation':'stop'},timeout=20)

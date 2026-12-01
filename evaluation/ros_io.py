"""Operator-side ROS subprocess transport, independent of the agent's tools."""
import json,os,subprocess


def default_container():
    return os.getenv('ROBOT_DOCKER_CONTAINER', 'csci5551-course-slim')


class RosIO:
    def __init__(self, container=None):
        self.container = container or default_container()
        self.entrypoint=os.getenv('ROBOT_DOCKER_ENTRYPOINT', '/usr/local/bin/room-memory-entrypoint')

    def command(self,script,*args):
        return ['docker','exec','-i', self.container, self.entrypoint, 'python3', script, *args]

    def call(self,payload,timeout=None):
        args=self.command('/project/scripts/robot_geometry.py')
        limit=timeout or max(45,payload.get('wall_timeout_s',0)+15,payload.get('timeout_s',0)+20)
        process=subprocess.run(args,input=json.dumps(payload),text=True,capture_output=True,timeout=limit)
        if process.returncode:raise RuntimeError('ros_process_failed:'+process.stderr[-2000:])
        return json.loads(process.stdout)
    def stop(self):return self.call({'operation':'stop'},timeout=20)

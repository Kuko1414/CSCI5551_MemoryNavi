#!/usr/bin/env python3
"""Prepare a ROS container bound to this checkout and build the three course packages."""
import argparse
import os
import subprocess

from project import ROOT, STATE, CONTAINER, DOMAIN, PORT, ENTRYPOINT, container_info, docker_exec, stop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', default='csci5551-room-memory:humble', help='Local Spark ROS image')
    parser.add_argument('--build-image', action='store_true', help='Build from the Spark base image using docker/Dockerfile')
    parser.add_argument('--recreate', action='store_true', help='Replace this checkout’s existing container')
    args = parser.parse_args()
    info = container_info()
    if args.recreate and info:
        stop()
        subprocess.run(['docker', 'rm', CONTAINER], check=True)
        info = None
    elif STATE.exists():
        raise SystemExit('Stop this checkout’s running simulation before rebuilding ROS.')
    if args.build_image or subprocess.run(['docker', 'image', 'inspect', args.image],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        subprocess.run(['docker', 'build', '-f', str(ROOT/'docker/Dockerfile'),
                        '-t', args.image, str(ROOT)], check=True)
    url = f'tcp://127.0.0.1:{PORT}/room_robot'
    if info:
        image_id = subprocess.check_output(['docker', 'image', 'inspect', args.image,
                                            '--format', '{{.Id}}'], text=True).strip()
        env = dict(v.split('=', 1) for v in info['Config']['Env'])
        if info['Image'] != image_id or env.get('WEBOTS_CONTROLLER_URL') != url or env.get('ROS_DOMAIN_ID') != DOMAIN:
            raise SystemExit('Image, domain or port changed. Use --recreate for this checkout.')
        subprocess.run(['docker', 'start', CONTAINER], check=True)
    else:
        subprocess.run(['docker', 'run', '-d', '--name', CONTAINER, '--network', 'host',
                        '--user', f'{os.getuid()}:{os.getgid()}', '-w', '/project', '-e', 'HOME=/tmp',
                        '-e', 'ROS_LOG_DIR=/tmp/room-memory-ros-logs', '-e', f'ROS_DOMAIN_ID={DOMAIN}',
                        '-e', 'ROS_LOCALHOST_ONLY=1', '-e', 'RMW_IMPLEMENTATION=rmw_cyclonedds_cpp',
                        '-e', 'WEBOTS_HOME=/opt/ros/humble', '-e', f'WEBOTS_CONTROLLER_URL={url}',
                        '-v', f'{ROOT}:/project', '-v', f'{ROOT}/docker/entrypoint.sh:{ENTRYPOINT}:ro',
                        '--entrypoint', ENTRYPOINT, args.image, 'sleep', 'infinity'], check=True)
    docker_exec('bash', '-c', 'cd /project/ros2_ws && colcon build --symlink-install')
    print(f'Built ROS in {CONTAINER}. Start the stack with project.py up or project.py evaluation.')


if __name__ == '__main__':
    main()

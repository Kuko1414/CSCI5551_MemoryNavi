#!/usr/bin/env python3
"""Start the Spark Webots apartment with either its demo or evaluation bridge."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / '.runtime'
STATE = RUNTIME / 'webots.json'
CONTAINER = os.getenv('ROBOT_DOCKER_CONTAINER', 'csci5551-course-slim')
DOMAIN = os.getenv('ROS_DOMAIN_ID', '69')
PORT = int(os.getenv('WEBOTS_PORT', '1251'))
ENTRYPOINT = '/usr/local/bin/room-memory-entrypoint'


def container_info():
    result = subprocess.run(['docker', 'inspect', '--type', 'container', CONTAINER],
                            capture_output=True, text=True)
    if result.returncode:
        return None
    info = json.loads(result.stdout)[0]
    if not any(m['Source'] == str(ROOT) and m['Destination'] == '/project' for m in info['Mounts']):
        raise SystemExit(f'{CONTAINER} is attached to a different checkout.')
    return info


def docker_exec(*command, detach=False):
    args = ['docker', 'exec', '-d' if detach else '-i', CONTAINER, ENTRYPOINT]
    subprocess.run([*args, *command], check=True)


def process_ticks(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rpartition(')')[2].split()[19]
    except FileNotFoundError:
        return None


def stop():
    info = container_info()
    if STATE.exists():
        state = json.loads(STATE.read_text())
        owner = state.get('container', 'csci5551-room-memory')
        if owner != CONTAINER:
            raise SystemExit(f'Use ROBOT_DOCKER_CONTAINER={owner} to stop this stack.')
        pid = state['pid']
        if state.get('start_ticks') is not None and process_ticks(pid) == state['start_ticks']:
            instances = subprocess.check_output(['flatpak', 'ps', '--columns=instance,pid'], text=True)
            instance = next((row.split()[0] for row in instances.splitlines()
                             if row.split()[-1:] == [str(pid)]), None)
            if instance:
                subprocess.run(['flatpak', 'kill', instance], check=True)
            else:
                os.killpg(pid, signal.SIGTERM)
        STATE.unlink()
    if info and info['State']['Running']:
        subprocess.run(['docker', 'stop', '--timeout', '5', CONTAINER], check=True)


def start(mode):
    info = container_info()
    if not info:
        raise SystemExit('Create the course container with python3 scripts/bootstrap.py.')
    config = dict(v.split('=', 1) for v in info['Config']['Env'])
    controller_url = f'tcp://127.0.0.1:{PORT}/room_robot'
    if config.get('ROS_DOMAIN_ID') != DOMAIN or config.get('WEBOTS_CONTROLLER_URL') != controller_url:
        raise SystemExit('Use the same ROS_DOMAIN_ID and WEBOTS_PORT as bootstrap.')
    if STATE.exists():
        raise SystemExit(f'This checkout has a recorded stack. Run project.py stop before {mode}.')
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', PORT)) == 0:
            raise SystemExit(f'Webots port {PORT} is in use.')
    subprocess.run(['docker', 'start', CONTAINER], check=True, stdout=subprocess.DEVNULL)
    RUNTIME.mkdir(exist_ok=True)
    runtime = f'/run/user/{os.getuid()}'
    env = os.environ.copy()
    env.update(DISPLAY=env.get('DISPLAY') or ':0',
               XAUTHORITY=env.get('XAUTHORITY') or f'{runtime}/gdm/Xauthority',
               XDG_RUNTIME_DIR=runtime, DBUS_SESSION_BUS_ADDRESS=f'unix:path={runtime}/bus')
    cmd = ['flatpak', 'run', '--socket=x11', f'--filesystem={ROOT}', 'com.cyberbotics.webots',
           '--batch', '--mode=realtime', '--minimize', '--no-rendering', '--stdout', '--stderr',
           f'--port={PORT}', str(ROOT / 'assets/worlds/complete_apartment.wbt')]
    with (RUNTIME / 'webots.log').open('w') as log:
        process = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    STATE.write_text(json.dumps(dict(pid=process.pid, start_ticks=process_ticks(process.pid),
                                     container=CONTAINER, mode=mode, domain=DOMAIN, port=PORT)))
    try:
        time.sleep(2)
        if process.poll() is not None:
            raise RuntimeError((RUNTIME / 'webots.log').read_text()[-2500:])
        bridge = ['ros2', 'run', 'room_memory', 'sim_bridge']
        if mode == 'evaluation':
            bridge = ['ros2', 'run', 'room_memory', 'evaluation_bridge',
                      '--snapshot', '/project/memory/complete_apartment/snapshot_v1',
                      '--answers', '/project/evaluation/phase2/answers.private.json']
        docker_exec('bash', '-c', 'exec "$@" > /project/.runtime/sim.log 2>&1', 'bridge', *bridge, detach=True)
        docker_exec('python3', '/project/scripts/configure_native_nav2.py', '/tmp/course-nav2.yaml')
        docker_exec('bash', '-c', 'exec ros2 launch room_memory_bringup navigation.launch.py '
                    'nav2_params:=/tmp/course-nav2.yaml > /project/.runtime/nav.log 2>&1', detach=True)
    except BaseException:
        stop()
        raise
    print(f'Started {mode} on domain {DOMAIN}, port {PORT}. Logs: {RUNTIME}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['up', 'evaluation', 'stop', 'build', 'status', 'shell'])
    command = parser.parse_args().command
    if command in ('up', 'evaluation'):
        start(command)
    elif command == 'stop':
        stop()
    elif command == 'status':
        info = container_info()
        print(CONTAINER, info['State']['Status'] if info else 'absent')
        if STATE.exists():
            print(STATE.read_text())
        for name in ('webots', 'sim', 'nav'):
            path = RUNTIME / f'{name}.log'
            if path.exists():
                print(f'[{name}]', *path.read_text(errors='replace').splitlines()[-3:], sep='\n')
    elif not container_info():
        raise SystemExit('Create the course container with python3 scripts/bootstrap.py.')
    elif command == 'build':
        docker_exec('bash', '-c', 'cd /project/ros2_ws && colcon build --symlink-install')
    else:
        os.execvp('docker', ['docker', 'exec', '-it', CONTAINER, ENTRYPOINT, 'bash'])


if __name__ == '__main__':
    main()

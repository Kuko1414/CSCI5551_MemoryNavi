#!/usr/bin/env python3
"""Own only the course container and its Webots process; never stop other stacks."""
from __future__ import annotations
import argparse,json,os,signal,socket,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=ROOT/'.runtime'
CONTAINER='csci5551-room-memory'


def run(args,**kwargs):
    return subprocess.run(args,check=True,**kwargs)


def owned_container(allow_missing=False):
    result=subprocess.run(['docker','inspect',CONTAINER],capture_output=True,text=True)
    if result.returncode:
        if allow_missing:return False
        raise SystemExit('Project container is missing; run scripts/bootstrap.py first.')
    info=json.loads(result.stdout)[0]
    if not any(m.get('Source')==str(ROOT) and m.get('Destination')=='/project' for m in info['Mounts']):
        raise SystemExit('Container name belongs to another workspace; refusing to operate on it.')
    return True


def container_command(args,detach=False):
    owned_container()
    forwarded=[item for key in ('QWEN_BASE_URL','QWEN_API_KEY') if key in os.environ for item in ('-e',key)]
    cmd=['docker','exec']+(['-d'] if detach else [])+forwarded+['-e',f'ROOM_MEMORY_HOST_ROOT={ROOT}',CONTAINER,'/usr/local/bin/room-memory-entrypoint']+args
    return run(cmd)


def live(pid):
    try:os.kill(pid,0);return True
    except ProcessLookupError:return False


def start_ticks(pid):
    return Path(f'/proc/{pid}/stat').read_text().rpartition(')')[2].split()[19]


def stop():
    exists=owned_container(allow_missing=True)
    # Container-wide termination is safe: this is a dedicated project container.
    state=RUNTIME/'webots.json'
    if state.exists():
        info=json.loads(state.read_text());pid=info['pid']
        if live(pid):
            if info.get('start_ticks')!=start_ticks(pid):raise SystemExit('Webots PID ownership changed; refusing to signal it.')
            os.killpg(pid,signal.SIGTERM)
        state.unlink()
    if exists:subprocess.run(['docker','stop','--timeout','5',CONTAINER],check=False,stdout=subprocess.DEVNULL)


def start(layout):
    owned_container()
    RUNTIME.mkdir(exist_ok=True)
    if (RUNTIME/'webots.json').exists():
        info=json.loads((RUNTIME/'webots.json').read_text())
        if live(info['pid']):raise SystemExit('Course Webots is already running; stop it before changing layouts.')
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',1235))==0:raise SystemExit('Port 1235 is occupied.')
    run(['docker','start',CONTAINER],stdout=subprocess.DEVNULL)
    env=os.environ.copy();env.update(DISPLAY=os.environ.get('DISPLAY') or ':0',
        XAUTHORITY=os.environ.get('XAUTHORITY') or f'/run/user/{os.getuid()}/gdm/Xauthority',
        XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',
        DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus')
    world=ROOT/'assets/worlds'/f'{layout}.wbt'
    cmd=['flatpak','run','--socket=x11',f'--filesystem={ROOT}',
         'com.cyberbotics.webots','--batch','--mode=realtime','--minimize','--no-rendering',
         '--stdout','--stderr','--port=1235',str(world)]
    log=(RUNTIME/'webots.log').open('w')
    process=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True)
    (RUNTIME/'webots.json').write_text(json.dumps(dict(pid=process.pid,start_ticks=start_ticks(process.pid),layout=layout,world=str(world))))
    time.sleep(2)
    if process.poll() is not None:raise SystemExit((RUNTIME/'webots.log').read_text()[-4000:])
    # Fixed argument positions; the shell receives no interpolated user instruction.
    bridge(layout)
    print(f'Started {layout}; logs: {RUNTIME}')


def bridge(layout):
    container_command(['bash','-c','exec ros2 run room_memory sim_bridge --ros-args -p layout:="$1" > /project/.runtime/sim.log 2>&1','bridge',layout],detach=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['start','up','resume','switch','stop','build','status','shell','nav','agent'])
    p.add_argument('--layout',choices=['complete_apartment','layout_a','layout_b'],default='complete_apartment')
    p.add_argument('--profile',default='qwen36_35b')
    p.add_argument('--robot-only',action='store_true',help='Start ROS/Nav2 without the legacy task nodes.')
    a=p.parse_args()
    if a.command=='start':start(a.layout)
    elif a.command=='up':
        start(a.layout)
        run([sys.executable,__file__,'nav','--layout',a.layout])
        if not a.robot_only and a.layout!='complete_apartment':
            run([sys.executable,__file__,'agent','--layout',a.layout,'--profile',a.profile])
    elif a.command in ('resume','switch'):
        state=RUNTIME/'webots.json'
        if not state.exists():raise SystemExit('No existing course Webots process.')
        info=json.loads(state.read_text())
        if not live(info['pid']) or start_ticks(info['pid'])!=info['start_ticks']:raise SystemExit('Recorded Webots process is unavailable.')
        if a.command=='switch':
            container_command(['python3','/project/scripts/load_world.py',a.layout])
            time.sleep(.5)  # Let the acknowledged supervisor request leave the old controller.
            run(['docker','restart','--timeout','5',CONTAINER],stdout=subprocess.DEVNULL)
            info.update(layout=a.layout,world=str(ROOT/'assets/worlds'/f'{a.layout}.wbt'))
            state.write_text(json.dumps(info))
        elif info['layout']!=a.layout:raise SystemExit('resume layout must match the loaded world')
        bridge(a.layout)
        run([sys.executable,__file__,'nav','--layout',a.layout])
        if not a.robot_only and a.layout!='complete_apartment':
            run([sys.executable,__file__,'agent','--layout',a.layout,'--profile',a.profile])
    elif a.command=='stop':stop()
    elif a.command=='build':container_command(['bash','-c','cd /project/ros2_ws && colcon build --symlink-install'])
    elif a.command=='status':
        subprocess.run(['docker','ps','--filter',f'name=^{CONTAINER}$','--format','{{.Names}} {{.Status}}'])
        for name in ['webots','sim','nav']:
            f=RUNTIME/f'{name}.log'
            if f.exists():print(f'\n{name}:\n'+'\n'.join(f.read_text(errors="replace").splitlines()[-8:]))
    elif a.command=='nav':
        container_command(['python3','/project/scripts/configure_native_nav2.py','/tmp/csci5551-nav2-agent.yaml'])
        container_command(['bash','-c','exec ros2 launch /project/ros2_ws/src/room_memory_bringup/launch/navigation.launch.py layout:="$1" nav2_params:=/tmp/csci5551-nav2-agent.yaml > /project/.runtime/nav.log 2>&1','nav',a.layout],detach=True)
    elif a.command=='agent':
        if a.layout=='complete_apartment':raise SystemExit('Use main.py / agent.run_task for the apartment; its phase-two memory study is not implemented yet.')
        container_command(['bash','-c','exec ros2 run room_memory memory_server --ros-args -p layout:="$1" > /project/.runtime/memory.log 2>&1','memory',a.layout],detach=True)
        container_command(['bash','-c','exec ros2 run room_memory task_server --ros-args -p layout:="$1" -p profile:="$2" > /project/.runtime/agent.log 2>&1','agent',a.layout,a.profile],detach=True)
    else:os.execvp('docker',['docker','exec','-it',CONTAINER,'/usr/local/bin/room-memory-entrypoint','bash'])


if __name__=='__main__':main()

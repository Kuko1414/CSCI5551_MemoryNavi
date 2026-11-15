#!/usr/bin/env python3
"""Build/recreate only the explicitly owned course container and local workspace."""
import argparse,json,os,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];NAME='csci5551-room-memory'


def run(args,**kw):return subprocess.run(args,check=True,**kw)


def main():
    p=argparse.ArgumentParser();p.add_argument('--recreate',action='store_true');a=p.parse_args()
    state=ROOT/'.runtime/webots.json'
    if state.exists() and not a.recreate:
        try:os.kill(json.loads(state.read_text())['pid'],0)
        except ProcessLookupError:pass
        else:raise SystemExit('Stop the project first, or use --recreate explicitly.')
    existing=subprocess.run(['docker','inspect',NAME],capture_output=True,text=True)
    if existing.returncode==0:
        info=json.loads(existing.stdout)[0]
        if not any(m.get('Source')==str(ROOT) and m.get('Destination')=='/project' for m in info['Mounts']):raise SystemExit('Container name belongs to another workspace.')
        if a.recreate:
            run([sys.executable,str(ROOT/'scripts/project.py'),'stop'])
            run(['docker','rm',NAME]);existing.returncode=1
    run(['docker','build','--progress=plain','-f',str(ROOT/'docker/Dockerfile'),'-t','csci5551-room-memory:humble',str(ROOT)])
    if existing.returncode:
        run(['docker','run','-d','--name',NAME,'--label','memorynavi.course_project=true','--network','host',
             '--user',f'{os.getuid()}:{os.getgid()}','-e','HOME=/tmp','-e','ROS_LOG_DIR=/tmp/room-memory-ros-logs',
             '-e','WEBOTS_CONTROLLER_URL=tcp://127.0.0.1:1235/room_robot','-v',f'{ROOT}:/project','csci5551-room-memory:humble'])
    else:
        image_id=subprocess.check_output(['docker','image','inspect','csci5551-room-memory:humble','--format','{{.Id}}'],text=True).strip()
        if image_id!=info['Image']:raise SystemExit('Image changed; use bootstrap.py --recreate to replace this project container.')
        run(['docker','start',NAME])
    entry=['docker','exec',NAME,'/usr/local/bin/room-memory-entrypoint']
    # The checked-in research world/map and base Nav2 config are a tested set.
    # Rebuilding ROS must not silently regenerate a different scene or config.
    required=['assets/worlds/complete_apartment.wbt','assets/maps/complete_apartment.yaml',
              'assets/maps/complete_apartment.pgm','assets/scenes/complete_apartment.json','configs/nav2.yaml']
    missing=[p for p in required if not (ROOT/p).exists()]
    if missing:raise SystemExit('Restore the checked-in research assets before bootstrap: '+', '.join(missing))
    run(entry+['bash','-c','cd /project/ros2_ws && colcon build --symlink-install'])
    inventory={'image':subprocess.check_output(['docker','inspect',NAME,'--format','{{.Image}}'],text=True).strip(),
               'base_image':subprocess.check_output(['docker','image','inspect','memorynavi:humble-uv-20260812','--format','{{.Id}}'],text=True).strip(),
               'architecture':subprocess.check_output(['uname','-m'],text=True).strip(),
               'ros_packages':subprocess.check_output(entry+['dpkg-query','-W','ros-humble-navigation2','ros-humble-nav2-bringup','ros-humble-webots-ros2-driver'],text=True)}
    (ROOT/'configs/environment_inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    print('Bootstrap complete. Run: make robot-up (tested apartment research runtime)')


if __name__=='__main__':main()

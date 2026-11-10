#!/usr/bin/env bash
# Native Ubuntu 22.04 / ROS 2 Humble runner for the supplied course project.
# It does not install packages, change the original project scripts, or start Docker.
set -e -o pipefail

usage() {
    cat <<'EOF'
Usage: bash scripts/room-memory-wsl.sh COMMAND [arguments]

  build                       Build the three ROS packages and configure Nav2
  webots [LAYOUT]             Run Linux Webots in WSLg (keep this terminal open)
  bridge [LAYOUT]             Connect the robot controller (another terminal)
  nav [LAYOUT]                Run Nav2 (another terminal)
  memory [layout_a|layout_b]   Run the memory service (another terminal)
  agent [layout_a|layout_b]    Run the task server with Spark Qwen (another terminal)
  check                       Capture sensor evidence without moving the robot
  api-check                   Check the authenticated Spark model list
  test                        Run the project's offline Python tests
  topics                      List ROS topics in domain 55
  navigate pose|reset|goto ..  Run the existing physical navigation CLI
  episode --task ...          Run and independently score an existing task
  ros2 ...                    Run another ROS CLI command in this environment

LAYOUT: layout_a, layout_b or complete_apartment (development scene).
The source tree must be accessible as /project. ROS uses /usr/bin/python3.
No virtualenv or Conda environment should be active. Stop foreground nodes
with Ctrl+C in their own terminals before closing Webots or changing layout.
EOF
}

command_name="${1:-help}"
if [[ "$command_name" == help || "$command_name" == --help || "$command_name" == -h ]]; then
    usage
    exit 0
fi
shift
case "$command_name" in
    build|webots|bridge|nav|memory|agent|check|api-check|test|topics|navigate|episode|ros2) ;;
    *) usage >&2; exit 2 ;;
esac

if [[ -n "${VIRTUAL_ENV:-}" || -n "${CONDA_PREFIX:-}" ]]; then
    echo 'Deactivate virtualenv/Conda before running the native ROS stack.' >&2
    exit 2
fi
if [[ ! -f /project/ros2_ws/src/room_memory/package.xml ]]; then
    echo '/project must point to the extracted CSCI5551_MemoryNavi source tree.' >&2
    exit 2
fi
export ROOM_MEMORY_HOST_ROOT
ROOM_MEMORY_HOST_ROOT="$(realpath /project)"
cd "$ROOM_MEMORY_HOST_ROOT"
export WEBOTS_HOME="${WEBOTS_HOME:-/usr/local/webots}"

layout=layout_a
case "$command_name" in
    webots|bridge|nav|memory|agent)
        layout="${1:-layout_a}"
        if [[ "$layout" != layout_a && "$layout" != layout_b && "$layout" != complete_apartment ]]; then
            echo 'Layout must be layout_a, layout_b or complete_apartment.' >&2
            exit 2
        fi
        if (( $# > 1 )); then
            echo 'Only one layout argument is accepted.' >&2
            exit 2
        fi
        ;;
esac

# Keep the WSLg display environment; do not replace it with GNOME/Xauthority paths.
# Launch the GUI before sourcing ROS library paths.
if [[ "$command_name" == webots ]]; then
    export MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA
    if [[ ! -x "$WEBOTS_HOME/webots" ]]; then
        echo "Linux Webots is missing at $WEBOTS_HOME/webots." >&2
        exit 2
    fi
    exec "$WEBOTS_HOME/webots" --batch --mode=realtime --stdout --stderr --port=1235 \
        "$ROOM_MEMORY_HOST_ROOT/assets/worlds/$layout.wbt"
fi

if [[ ! -f /opt/ros/humble/setup.bash ]]; then
    echo 'Install ROS 2 Humble for Ubuntu 22.04 first.' >&2
    exit 2
fi
source /opt/ros/humble/setup.bash
if [[ -f "$ROOM_MEMORY_HOST_ROOT/ros2_ws/install/setup.bash" ]]; then
    source "$ROOM_MEMORY_HOST_ROOT/ros2_ws/install/setup.bash"
elif [[ "$command_name" != build && "$command_name" != api-check && "$command_name" != test ]]; then
    echo 'Build first: bash scripts/room-memory-wsl.sh build' >&2
    exit 2
fi

export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export WEBOTS_CONTROLLER_IP="${WEBOTS_CONTROLLER_IP:-127.0.0.1}"
export WEBOTS_CONTROLLER_URL="tcp://$WEBOTS_CONTROLLER_IP:1235/room_robot"
export PYTHONUNBUFFERED=1
export PYTHONPATH="$WEBOTS_HOME/lib/controller/python${PYTHONPATH:+:$PYTHONPATH}"

case "$command_name" in
    build)
        /usr/bin/python3 scripts/configure_nav2.py
        cd ros2_ws
        exec /usr/bin/colcon build --symlink-install \
            --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
        ;;
    bridge)
        if [[ ! -x "$WEBOTS_HOME/webots-controller" ]]; then
            echo "Webots controller launcher missing: $WEBOTS_HOME/webots-controller" >&2
            exit 2
        fi
        mkdir -p "$ROOM_MEMORY_HOST_ROOT/.runtime"
        cat > "$ROOM_MEMORY_HOST_ROOT/.runtime/wsl-sim-bridge.py" <<'PY'
from room_memory.sim_bridge import main

if __name__ == '__main__':
    main()
PY
        exec "$WEBOTS_HOME/webots-controller" \
            --protocol=tcp --ip-address="$WEBOTS_CONTROLLER_IP" --port=1235 --robot-name=room_robot \
            "$ROOM_MEMORY_HOST_ROOT/.runtime/wsl-sim-bridge.py" \
            --ros-args -p "project_root:=$ROOM_MEMORY_HOST_ROOT" -p "layout:=$layout"
        ;;
    nav)
        exec /opt/ros/humble/bin/ros2 launch room_memory_bringup navigation.launch.py \
            "project_root:=$ROOM_MEMORY_HOST_ROOT" "layout:=$layout"
        ;;
    memory)
        exec /opt/ros/humble/bin/ros2 run room_memory memory_server \
            --ros-args -p "project_root:=$ROOM_MEMORY_HOST_ROOT" -p "layout:=$layout"
        ;;
    agent)
        # Parse dotenv as data, not executable shell commands. Existing environment
        # variables take precedence, matching the supplied API client's behavior.
        exec /usr/bin/python3 - "$ROOM_MEMORY_HOST_ROOT" "$layout" <<'PY'
import os
import sys
from pathlib import Path
from dotenv import dotenv_values

root, layout = sys.argv[1:]
settings = dotenv_values(Path(root) / '.env')
for key in ('QWEN_BASE_URL', 'QWEN_API_KEY'):
    if key not in os.environ and settings.get(key):
        os.environ[key] = settings[key]
if os.environ.get('QWEN_BASE_URL', '').rstrip('/') != 'http://192.168.8.140:8012/v1':
    raise SystemExit('Set QWEN_BASE_URL=http://192.168.8.140:8012/v1 in .env; remove stale overrides.')
key = os.environ.get('QWEN_API_KEY', '')
if not key or key.startswith('replace-') or any(c.isspace() for c in key):
    raise SystemExit('Set your personal QWEN_API_KEY in .env; the key is not included in the ZIP.')
cli = '/opt/ros/humble/bin/ros2'
os.execv(cli, [cli, 'run', 'room_memory', 'task_server', '--ros-args',
               '-p', 'project_root:=' + root, '-p', 'layout:=' + layout,
               '-p', 'profile:=qwen36_35b'])
PY
        ;;
    check) exec /usr/bin/python3 scripts/check_stack.py ;;
    api-check) exec /usr/bin/python3 -m clients.qwen_client --models ;;
    test) exec env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest tests clients/tests -q ;;
    topics) exec /opt/ros/humble/bin/ros2 topic list ;;
    navigate) exec /opt/ros/humble/bin/ros2 run room_memory navigate "$@" ;;
    episode) exec /usr/bin/python3 evaluation/run_episode.py "$@" ;;
    ros2) exec /opt/ros/humble/bin/ros2 "$@" ;;
esac

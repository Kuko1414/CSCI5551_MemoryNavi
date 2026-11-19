#!/usr/bin/env bash
# Evaluation-only controller: restores the snapshot and publishes hidden truth.
set -e
source /opt/ros/humble/setup.bash
source /opt/room_memory/install/setup.bash
export PYTHONPATH="/project/ros2_ws/src/room_memory:/project:/usr/local/webots/lib/controller/python:$PYTHONPATH"
if [[ -n "${EVALUATION_PYTHON_BOOTSTRAP:-}" ]]; then
    export PYTHONPATH="$EVALUATION_PYTHON_BOOTSTRAP:$PYTHONPATH"
fi
if [[ $# -gt 0 ]]; then
    exec "$@"
fi
mkdir -p /tmp/room-memory
python3 /project/scripts/configure_native_nav2.py /tmp/room-memory/nav2_agent.yaml
"$WEBOTS_HOME/webots" --batch --mode=realtime --no-rendering --minimize --stdout --stderr --port=1235 \
    /project/assets/worlds/complete_apartment.wbt > /tmp/room-memory/webots.log 2>&1 &
webots_pid=$!
cat > /tmp/room-memory/evaluation-controller.py <<'PY'
from room_memory.evaluation_bridge import main
main()
PY
"$WEBOTS_HOME/webots-controller" --protocol=tcp --ip-address=127.0.0.1 --port=1235 \
    --robot-name=room_robot /tmp/room-memory/evaluation-controller.py \
    --snapshot /project/memory/complete_apartment/snapshot_v1 \
    --answers /project/evaluation/phase2/answers.private.json \
    --ros-args -p project_root:=/project -p layout:=complete_apartment \
    > /tmp/room-memory/bridge.log 2>&1 &
bridge_pid=$!
ros2 launch /project/ros2_ws/src/room_memory_bringup/launch/navigation.launch.py \
    project_root:=/project layout:=complete_apartment nav2_params:=/tmp/room-memory/nav2_agent.yaml \
    > /tmp/room-memory/nav.log 2>&1 &
nav_pid=$!
trap 'kill "$bridge_pid" "$nav_pid" "$webots_pid" 2>/dev/null; wait' EXIT
wait -n "$bridge_pid" "$nav_pid" "$webots_pid"

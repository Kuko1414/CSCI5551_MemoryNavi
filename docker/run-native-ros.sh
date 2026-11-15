#!/usr/bin/env bash
set -e
layout="${LAYOUT:-complete_apartment}"
mkdir -p /tmp/room-memory
cat > /tmp/room-memory/sim-bridge.py <<'PY'
from room_memory.sim_bridge import main
main()
PY
"$WEBOTS_HOME/webots-controller" --protocol=tcp --ip-address=127.0.0.1 \
    --port=1235 --robot-name=room_robot /tmp/room-memory/sim-bridge.py \
    --ros-args -p project_root:=/project -p "layout:=$layout" \
    > /tmp/room-memory/bridge.log 2>&1 &
bridge_pid=$!
ros2 launch room_memory_bringup navigation.launch.py \
    project_root:=/project "layout:=$layout" nav2_params:=/project/configs/nav2_native.yaml \
    > /tmp/room-memory/nav.log 2>&1 &
nav_pid=$!
trap 'kill "$bridge_pid" "$nav_pid" 2>/dev/null; wait' EXIT
wait -n "$bridge_pid" "$nav_pid"

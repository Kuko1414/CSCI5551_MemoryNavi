#!/usr/bin/env bash
set -e
layout="${LAYOUT:-layout_a}"
mkdir -p /project/results/docker /tmp/room-memory
python3 /project/scripts/configure_native_nav2.py /tmp/room-memory/nav2_agent.yaml

# All processes share one network namespace: controller TCP and DDS stay local.
# No model service or paid API request is started by this simulation stack.
trap 'kill "$webots_pid" "$bridge_pid" "$nav_pid" 2>/dev/null; wait' EXIT

webots_args=(--batch --mode=realtime --stdout --stderr --port=1235)
if [[ "${SIM_RENDERING:-off}" == off ]]; then
    webots_args+=(--no-rendering --minimize)
fi
"$WEBOTS_HOME/webots" "${webots_args[@]}" "/project/assets/worlds/$layout.wbt" \
    > /tmp/room-memory/webots.log 2>&1 &
webots_pid=$!

cat > /tmp/room-memory/sim-bridge.py <<'PY'
from room_memory.sim_bridge import main
main()
PY
"$WEBOTS_HOME/webots-controller" --protocol=tcp --ip-address=127.0.0.1 \
    --port=1235 --robot-name=room_robot /tmp/room-memory/sim-bridge.py \
    --ros-args -p project_root:=/project -p "layout:=$layout" \
    > /tmp/room-memory/bridge.log 2>&1 &
bridge_pid=$!
ros2 launch /project/ros2_ws/src/room_memory_bringup/launch/navigation.launch.py \
    project_root:=/project "layout:=$layout" nav2_params:=/tmp/room-memory/nav2_agent.yaml \
    > /tmp/room-memory/nav.log 2>&1 &
nav_pid=$!
wait -n "$webots_pid" "$bridge_pid" "$nav_pid"

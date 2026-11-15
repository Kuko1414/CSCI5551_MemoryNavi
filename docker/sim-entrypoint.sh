#!/usr/bin/env bash
set -e
source /opt/ros/humble/setup.bash
export PYTHONPATH="/project${PYTHONPATH:+:$PYTHONPATH}"
source /opt/room_memory/install/setup.bash
exec "$@"

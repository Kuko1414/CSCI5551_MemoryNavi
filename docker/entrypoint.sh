#!/usr/bin/env bash
set -e
source /opt/ros/humble/setup.bash
export PYTHONPATH="/project${PYTHONPATH:+:$PYTHONPATH}"
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
if [ -f /project/ros2_ws/install/setup.bash ]; then
  source /project/ros2_ws/install/setup.bash
fi
exec "$@"

#!/bin/bash
set -e
source /ros_ws/install/setup.bash
export PYTHONPATH="/project/src:$WEBOTS_HOME/lib/controller/python:$PYTHONPATH"
exec "$@"

#!/usr/bin/env python3
"""Run a command in this checkout's course ROS container."""
import sys

from project import container_info, docker_exec

if len(sys.argv) < 2:
    raise SystemExit('usage: python3 scripts/inside.py <command> [arguments...]')
if not container_info():
    raise SystemExit('Create the course container with python3 scripts/bootstrap.py.')
docker_exec(*sys.argv[1:])

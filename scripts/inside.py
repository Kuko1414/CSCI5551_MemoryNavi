#!/usr/bin/env python3
"""Run an argv command with the project container's ROS environment."""
import os,sys

if len(sys.argv)<2:raise SystemExit('usage: python3 scripts/inside.py <command> [arguments...]')
os.execvp('docker',['docker','exec',*(['-it'] if sys.stdin.isatty() else []),
                   'csci5551-room-memory','/usr/local/bin/room-memory-entrypoint',*sys.argv[1:]])

#!/usr/bin/env python3
"""Run ROS tool scripts without importing the host-only room_memory toolkit.

Bind-mounted checkouts contain agent/tools/room_memory.py. Import the installed
ROS package before adding the tool directory for the tools' sibling imports.
"""
import importlib
from pathlib import Path
import runpy
import sys


def main():
    script = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    importlib.import_module('room_memory')
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *sys.argv[2:]]
    runpy.run_path(str(script), run_name='__main__')


if __name__ == '__main__':
    main()

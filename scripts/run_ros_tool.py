#!/usr/bin/env python3
"""Run ROS tool scripts without importing the host-only room_memory toolkit.

Bind-mounted checkouts contain agent/tools/room_memory.py. Import the installed
ROS package before adding the tool directory for the tools' sibling imports.
"""
import importlib
import os
from pathlib import Path
import runpy
import sys


def main():
    registration = None
    if sys.argv[1] == '--task-id':
        token = sys.argv[2]
        if len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
            raise ValueError('invalid_task_token')
        del sys.argv[1:3]
        directory = Path('/tmp/memorynavi-tools') / token
        directory.mkdir(parents=True, exist_ok=True)
        registration = directory / f'{os.getpid()}.pid'
        registration.write_text(str(os.getpid()))
        os.environ['MEMORYNAVI_PHASE_EVENTS'] = '1'
    script = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    importlib.import_module('room_memory')
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *sys.argv[2:]]
    try:
        runpy.run_path(str(script), run_name='__main__')
    finally:
        if registration is not None:
            registration.unlink(missing_ok=True)


if __name__ == '__main__':
    main()

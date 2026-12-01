"""Check the merge's execution boundary, not the navigation algorithm."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_ros_tool_uses_ros_package_and_local_helpers(tmp_path):
    installed = tmp_path / 'installed'
    package = installed / 'room_memory'
    package.mkdir(parents=True)
    (package / '__init__.py').write_text('ORIGIN = "installed_ros"\n')
    tools = tmp_path / 'tool directory'
    tools.mkdir()
    (tools / 'room_memory.py').write_text('raise RuntimeError("host toolkit was imported")\n')
    (tools / 'helper.py').write_text('VALUE = 7\n')
    script = tools / 'probe.py'
    script.write_text('import json, sys, room_memory, helper\n'
                      'print(json.dumps([room_memory.ORIGIN, helper.VALUE, json.load(sys.stdin), sys.argv[1:]]))\n')
    env = os.environ.copy()
    env['PYTHONPATH'] = str(installed)
    result = subprocess.run([sys.executable, str(ROOT/'scripts/run_ros_tool.py'), str(script), 'arg'],
                            input='{"value": 3}', text=True, capture_output=True, env=env, check=True)
    assert json.loads(result.stdout) == ['installed_ros', 7, {'value': 3}, ['arg']]


def test_transport_routes_through_docker_ros_runner(monkeypatch):
    pytest.importorskip('agno')
    from agent.ros_transport import ros_command

    monkeypatch.setenv('ROBOT_DOCKER_CONTAINER', 'integration-test')
    assert ros_command('agent/tools/stop.py') == [
        'docker', 'exec', '-i', '-e', 'RCUTILS_LOGGING_USE_STDOUT=0', 'integration-test',
        '/usr/local/bin/room-memory-entrypoint', '/usr/bin/python3', '/project/scripts/run_ros_tool.py',
        '/project/agent/tools/stop.py',
    ]

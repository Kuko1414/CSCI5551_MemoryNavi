"""Run the ROS half of an Agent tool in the selected local runtime."""
import os
from pathlib import Path
import subprocess
import sys

from .config import PROJECT_DIR, WSL_DISTRO


SUBPROCESS_OPTIONS = (
    {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
)


def ros_command(script, wsl_command):
    runtime = os.getenv('ROBOT_RUNTIME', 'docker')
    python_command = ['/usr/bin/python3', '/project/scripts/run_ros_tool.py',
                      str(Path('/project') / script)]
    if runtime == 'local':
        entrypoint = os.getenv('ROBOT_ROS_ENTRYPOINT', '/usr/local/bin/sim-entrypoint.sh')
        return [entrypoint, *python_command]
    if runtime == 'docker':
        windows = sys.platform == 'win32'
        container = os.getenv('ROBOT_DOCKER_CONTAINER',
                              'csci5551-native-ros-1' if windows else 'csci5551-room-memory')
        entrypoint = os.getenv('ROBOT_DOCKER_ENTRYPOINT',
                               'sim-entrypoint.sh' if windows else '/usr/local/bin/room-memory-entrypoint')
        return ['docker', 'exec', '-i', '-e', 'RCUTILS_LOGGING_USE_STDOUT=0',
                container, entrypoint, *python_command]
    wsl_command = wsl_command.replace(
        'exec /usr/bin/python3 ' + script,
        'exec /usr/bin/python3 scripts/run_ros_tool.py ' + script,
    )
    return ['wsl.exe', '-d', WSL_DISTRO, '--cd', str(PROJECT_DIR),
            '--', 'bash', '-c', wsl_command]

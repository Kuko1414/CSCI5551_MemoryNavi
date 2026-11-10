"""Run the ROS half of an Agent tool in the selected local runtime."""
import os

from .config import PROJECT_DIR, WSL_DISTRO


def ros_command(script, wsl_command):
    container = os.getenv('ROBOT_DOCKER_CONTAINER', 'csci5551-native-ros-1')
    if os.getenv('ROBOT_RUNTIME', 'docker') == 'docker':
        return ['docker', 'exec', '-i', '-e', 'RCUTILS_LOGGING_USE_STDOUT=0',
                container, 'sim-entrypoint.sh', '/usr/bin/python3', script]
    return ['wsl.exe', '-d', WSL_DISTRO, '--cd', str(PROJECT_DIR),
            '--', 'bash', '-c', wsl_command]

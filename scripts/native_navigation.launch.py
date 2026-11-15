"""Send native Nav2 behaviors through the same velocity limits as path tracking."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import SetRemap


def generate_launch_description():
    source = os.path.join(get_package_share_directory('nav2_bringup'),'launch','navigation_launch.py')
    return LaunchDescription([
        DeclareLaunchArgument('params_file',default_value='/project/configs/nav2_native.yaml'),
        GroupAction([
            SetRemap(src='cmd_vel',dst='cmd_vel_nav'),
            IncludeLaunchDescription(PythonLaunchDescriptionSource(source),launch_arguments={
                'params_file':LaunchConfiguration('params_file'),'use_sim_time':'True',
                'autostart':'True','use_composition':'False'}.items()),
        ]),
    ])

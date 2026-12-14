"""Static apartment map and native Nav2 with the common velocity smoother."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import GroupAction, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node, SetRemap


def generate_launch_description():
    source = os.path.join(get_package_share_directory("nav2_bringup"), "launch", "navigation_launch.py")
    return LaunchDescription(
        [
            Node(package="room_memory", executable="sim_bridge"),
            Node(
                package="nav2_map_server",
                executable="map_server",
                name="map_server",
                parameters=[
                    {
                        "use_sim_time": True,
                        "yaml_filename": "/project/assets/maps/complete_apartment.yaml",
                    }
                ],
            ),
            Node(
                package="nav2_lifecycle_manager",
                executable="lifecycle_manager",
                name="lifecycle_manager_map",
                parameters=[{"use_sim_time": True, "autostart": True, "node_names": ["map_server"]}],
            ),
            GroupAction(
                [
                    SetRemap(src="cmd_vel", dst="cmd_vel_nav"),
                    IncludeLaunchDescription(
                        PythonLaunchDescriptionSource(source),
                        launch_arguments={
                            "params_file": "/project/config/nav2.yaml",
                            "use_sim_time": "True",
                            "autostart": "True",
                            "use_composition": "False",
                        }.items(),
                    ),
                ]
            ),
        ]
    )

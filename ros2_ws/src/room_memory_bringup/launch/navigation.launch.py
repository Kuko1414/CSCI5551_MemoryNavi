"""Start a static map and Nav2 against the isolated simulator truth TF."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def setup(context):
    root=LaunchConfiguration('project_root').perform(context)
    layout=LaunchConfiguration('layout').perform(context)
    config=LaunchConfiguration('nav2_params').perform(context) or os.path.join(root,'configs','nav2.yaml')
    navigation = os.path.join(root,'scripts','native_navigation.launch.py') if LaunchConfiguration('nav2_params').perform(context) else os.path.join(get_package_share_directory('nav2_bringup'),'launch','navigation_launch.py')
    return [
        Node(package='nav2_map_server',executable='map_server',name='map_server',output='screen',
             parameters=[{'use_sim_time':True,'yaml_filename':os.path.join(root,'assets','maps',layout+'.yaml')}]),
        Node(package='nav2_lifecycle_manager',executable='lifecycle_manager',name='lifecycle_manager_map',
             parameters=[{'use_sim_time':True,'autostart':True,'node_names':['map_server']}]),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(navigation),
             launch_arguments={'use_sim_time':'True','autostart':'True','params_file':config,'use_composition':'False'}.items())]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument('project_root',default_value='/project'),
                              DeclareLaunchArgument('layout',default_value='layout_a'),
                              DeclareLaunchArgument('nav2_params',default_value=''),OpaqueFunction(function=setup)])

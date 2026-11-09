"""Start a static map and Nav2 against the isolated simulator truth TF."""
import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def setup(context):
    root=LaunchConfiguration('project_root').perform(context)
    layout=LaunchConfiguration('layout').perform(context)
    config=os.path.join(root,'configs','nav2.yaml')
    nodes = [
        Node(package='nav2_map_server',executable='map_server',name='map_server',output='screen',
             parameters=[{'use_sim_time':True,'yaml_filename':os.path.join(root,'assets','maps',layout+'.yaml')}]),
        Node(package='nav2_lifecycle_manager',executable='lifecycle_manager',name='lifecycle_manager_map',
             parameters=[{'use_sim_time':True,'autostart':True,'node_names':['map_server']}]),
    ]
    servers = [
        ('nav2_controller', 'controller_server', [('cmd_vel', 'cmd_vel_nav')]),
        ('nav2_smoother', 'smoother_server', []),
        ('nav2_planner', 'planner_server', []),
        ('nav2_behaviors', 'behavior_server', [('cmd_vel', 'cmd_vel_nominal')]),
        ('nav2_bt_navigator', 'bt_navigator', []),
        ('nav2_waypoint_follower', 'waypoint_follower', []),
        ('nav2_velocity_smoother', 'velocity_smoother',
         [('cmd_vel', 'cmd_vel_nav'), ('cmd_vel_smoothed', 'cmd_vel_nominal')]),
    ]
    for package, name, remappings in servers:
        nodes.append(Node(package=package, executable=name, name=name, output='screen',
                          parameters=[config], remappings=remappings))
    nodes.append(Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                      name='lifecycle_manager_navigation', output='screen',
                      parameters=[{'use_sim_time': True, 'autostart': True,
                                   'node_names': [name for _, name, _ in servers]}]))
    for name in ('apf_controller', 'relative_motion_controller'):
        nodes.append(Node(package='room_memory', executable=name, name=name, output='screen',
                          parameters=[os.path.join(root, 'configs', 'robot_runtime.yaml')]))
    return nodes


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument('project_root',default_value='/project'),
                              DeclareLaunchArgument('layout',default_value='complete_apartment'),OpaqueFunction(function=setup)])

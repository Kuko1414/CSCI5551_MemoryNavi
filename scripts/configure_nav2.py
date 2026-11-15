#!/usr/bin/env python3
"""Derive a small Humble Nav2 configuration from the installed official defaults."""
import copy
from pathlib import Path
import yaml

root=Path('/project')
source=Path('/opt/ros/humble/share/nav2_bringup/params/nav2_params.yaml')
cfg=yaml.safe_load(source.read_text())
cfg.pop('amcl',None)
for name in ['local_costmap','global_costmap']:
    # Body: 0.32 x 0.18 m; wheel extrema: +/- (0.1166 + 0.06, 0.108057 + 0.035/2).
    p=cfg[name][name]['ros__parameters'];p.update(robot_base_frame='base_link',
        footprint='[[-0.1766, -0.125557], [0.1766, -0.125557], [0.1766, 0.125557], [-0.1766, 0.125557]]',
        footprint_padding=.01,resolution=.05)
    p.pop('robot_radius',None)
    p['plugins']=['static_layer','obstacle_layer','inflation_layer']
    p['static_layer']={'plugin':'nav2_costmap_2d::StaticLayer','map_subscribe_transient_local':True}
    p['obstacle_layer']={'plugin':'nav2_costmap_2d::ObstacleLayer','enabled':True,'observation_sources':'scan',
        'scan':{'topic':'/scan','data_type':'LaserScan','marking':True,'clearing':True,'max_obstacle_height':2.,
                'raytrace_max_range':10.,'raytrace_min_range':.05,'obstacle_max_range':8.,'obstacle_min_range':.05}}
    p['inflation_layer']={'plugin':'nav2_costmap_2d::InflationLayer','inflation_radius':.45,'cost_scaling_factor':3.}
    p.pop('voxel_layer',None)
    if name=='local_costmap':p.update(width=4,height=4,update_frequency=10.,publish_frequency=5.)
    else:p.update(update_frequency=2.,publish_frequency=1.,track_unknown_space=False)
ctrl=cfg['controller_server']['ros__parameters']
ctrl.update(controller_frequency=15.,min_y_velocity_threshold=.001,failure_tolerance=1.)
ctrl['progress_checker']['movement_time_allowance']=30.
ctrl['progress_checker']['required_movement_radius']=.15
ctrl['general_goal_checker'].update(xy_goal_tolerance=.12,yaw_goal_tolerance=.15)
ctrl['FollowPath']={'plugin':'nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController',
    'desired_linear_vel':.25,'lookahead_dist':.6,'min_lookahead_dist':.3,'max_lookahead_dist':.9,
    'lookahead_time':1.5,'rotate_to_heading_angular_vel':.6,'transform_tolerance':.3,
    'use_velocity_scaled_lookahead_dist':False,'min_approach_linear_velocity':.04,
    'approach_velocity_scaling_dist':.6,'use_collision_detection':True,
    'max_allowed_time_to_collision_up_to_carrot':1.,'use_regulated_linear_velocity_scaling':True,
    'use_cost_regulated_linear_velocity_scaling':True,'regulated_linear_scaling_min_radius':.9,
    'regulated_linear_scaling_min_speed':.10,'use_rotate_to_heading':True,
    'rotate_to_heading_min_angle':.5,'max_angular_accel':3.2,'allow_reversing':False}
cfg['planner_server']['ros__parameters']['GridBased'].update(allow_unknown=False,tolerance=.1)
cfg['velocity_smoother']['ros__parameters'].update(max_velocity=[.30,0.,.8],min_velocity=[-.25,0.,-.8],
    max_accel=[.5,0.,1.],max_decel=[-.5,0.,-1.],feedback='OPEN_LOOP',velocity_timeout=.5)
(root/'configs/nav2.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False))
print('Wrote configs/nav2.yaml from installed Humble defaults.')

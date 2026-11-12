"""Agent executor for Linux and Windows: whole-body planning and native braking."""
from pathlib import Path
import yaml


def configuration(root):
    cfg = yaml.safe_load((root/'configs/nav2.yaml').read_text())
    # Motion execution uses live lidar, not saved furniture/door occupancy.
    local = cfg['local_costmap']['local_costmap']['ros__parameters']
    local['plugins'] = ['obstacle_layer', 'inflation_layer']
    local.pop('static_layer')
    # The known static map remains a global route reference.
    planner = cfg['planner_server']['ros__parameters']
    planner['expected_planner_frequency'] = 1.
    planner['GridBased'] = dict(
        plugin='nav2_smac_planner/SmacPlannerLattice',
        lattice_filepath='/opt/ros/humble/share/nav2_smac_planner/sample_primitives/'
                         '5cm_resolution/0.5m_turning_radius/diff/output.json',
        tolerance=.03, allow_unknown=False, allow_reverse_expansion=False,
        max_planning_time=5., analytic_expansion_ratio=0., smooth_path=False,
        cache_obstacle_heuristic=True, cost_penalty=2., rotation_penalty=5.,
    )
    # Track short lattice segments instead of cutting across a 60 cm lookahead.
    cfg['controller_server']['ros__parameters']['FollowPath']['lookahead_dist'] = .2
    behavior = cfg['behavior_server']['ros__parameters']
    behavior.update(cycle_frequency=20., max_rotational_vel=.4,
                    min_rotational_vel=.04, rotational_acc_lim=.4)
    for name in ['backup', 'drive_on_heading']:
        behavior[name].update(acceleration_limit=.25, deceleration_limit=-.25,
                              minimum_speed=.015)
    cfg['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml'] = str(root/'configs/navigate_body.xml')
    return cfg


if __name__ == '__main__':
    import sys
    root = Path('/project')
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else root/'configs/nav2_native.yaml'
    output.write_text(yaml.safe_dump(configuration(root), sort_keys=False))

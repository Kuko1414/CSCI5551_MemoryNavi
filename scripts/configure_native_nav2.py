"""Windows development executor: plan in SE(2) using the whole robot footprint."""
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
    cfg['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml'] = str(root/'configs/navigate_body.xml')
    return cfg


if __name__ == '__main__':
    root = Path('/project')
    (root/'configs/nav2_native.yaml').write_text(yaml.safe_dump(configuration(root), sort_keys=False))

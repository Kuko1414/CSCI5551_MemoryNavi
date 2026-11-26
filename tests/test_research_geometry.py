import math
import pytest
from spatial_memory.approach import footprint_free,approach_candidates,plan_approach,crosses_portal,boundary_distance


def geometry():
    return {'world_sha256':'x','footprint':[[-.18,-.12],[.18,-.12],[.18,.12],[-.18,.12]],'footprint_padding':.01,
            'rooms':[{'polygon':[[-5,-5],[5,-5],[5,5],[-5,5]]}],'obstacles':[]}


def test_rectangular_footprint_orientation_and_interior_obstacle():
    g=geometry();g['obstacles']=[[-1,.16,1,1],[-1,-1,1,-.16]]
    assert footprint_free([0,0,0],g)
    assert not footprint_free([0,0,math.pi/2],g)
    g['obstacles']=[[-.02,-.02,.02,.02]]
    assert not footprint_free([0,0,0],g)


def test_approach_returns_full_heading_and_requires_live_planning():
    target={'aabb':[[0,0,0],[1,1,1]],'source_ref':'authorized_record'}
    offline=plan_approach(target,[-2,-2,0],geometry())
    assert offline['status']=='offline_candidate' and not offline['execution_allowed']
    calls=[]
    def planner(start,goal,timeout):calls.append(goal);return {'status':'succeeded','path':[start,goal]}
    result=plan_approach(target,[-2,-2,0],geometry(),planner=planner,backend='nav2')
    assert result['execution_allowed'] and len(result['goal_pose'])==3
    assert .59<=result['target_boundary_distance_m']<=.71
    assert result['goal_pose'] in calls


def test_requested_approach_distance_is_respected_before_planning():
    target = {'aabb': [[0, 0, 0], [1, 1, 1]], 'within_distance_m': .45}
    calls = []

    def planner(start, goal, timeout):
        calls.append(goal)
        return {'status': 'succeeded', 'path': [start, goal]}

    result = plan_approach(target, [-2, -2, 0], geometry(), planner=planner, backend='nav2')
    assert result['status'] == 'ready'
    assert calls and all(boundary_distance(goal[:2], target['aabb']) <= .45 for goal in calls)


def test_high_target_retains_oblique_candidates_but_rejects_impossible_height():
    camera={'k':[380,0,320,0,380,240,0,0,1],'width':640,'height':480,'base_z':.1}
    target={'aabb':[[0,0,1.26],[.1,1,1.86]]}
    candidates=approach_candidates(target,[-2,0,0],camera=camera)
    assert candidates and all(r['visibility']['occlusion_verified'] is False for r in candidates)
    assert not approach_candidates({'aabb':[[0,0,10],[.1,1,11]]},[-2,0,0],camera=camera)


def test_no_plan_and_geometry_missing_are_not_global_impossibility_claims():
    assert plan_approach({},[0,0,0],geometry())['status']=='no_geometry'
    result=plan_approach({'aabb':[[1,1,0],[2,2,1]]},[0,0,0],geometry(),
        planner=lambda *args:{'status':'failed'},max_plan_attempts=2,backend='nav2')
    assert result['status']=='no_path' and len(result['attempts'])==2
    assert result['attempts'][0]['goal_pose'][:2]!=result['attempts'][1]['goal_pose'][:2]
    assert result['global_impossibility_proven'] is False


def test_connection_detour_does_not_verify_the_requested_door():
    portal={'center':[0,0],'width':1.,'approach_poses':[{'position':[-1,0]},{'position':[1,0]}]}
    assert crosses_portal([[-1,0,0],[1,0,0]],portal)
    assert not crosses_portal([[-1,0,0],[-1,3,0],[1,3,0],[1,0,0]],portal)

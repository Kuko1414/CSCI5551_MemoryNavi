"""One bounded recovery using the existing lidar/body and native Nav2 tools."""
from __future__ import annotations

import asyncio
import json
import math

from agno.tools.function import ToolResult

from .check_occupation import check_occupation
from .get_observation import get_observation
from .motion_geometry import DIRECTION_ANGLES, XY_TOLERANCE_M
from .navigate_to import navigate_to
from .stop import stop

SIDE_DIRECTIONS = ('front_left','left','back_left','back_right','right','front_right')
BACK_DISTANCE_M = .30
BACK_SPEED_M_S = .05
SIDE_DISTANCE_M = .40
SIDE_SPEED_M_S = .15


def select_exit(scan, target=None):
    """Rank executable side sweeps; never infer free space from image labels."""
    pose = scan['robot_pose']
    options = scan['navigation_options']
    candidates = []
    for direction in SIDE_DIRECTIONS:
        option = options[direction]
        distance = min(SIDE_DISTANCE_M,option['available_body_travel_m'])
        if not option['rotation_clear'] or distance <= 0 or option['stopping_speed_m_s'] <= 0:
            continue
        turn = math.radians(DIRECTION_ANGLES[direction])
        bearing = pose[2]+turn
        endpoint = [pose[0]+distance*math.cos(bearing),pose[1]+distance*math.sin(bearing)]
        gain = math.dist(pose[:2],target)-math.dist(endpoint,target) if target is not None else None
        candidates.append(dict(direction=direction,distance_m=distance,turn_rad=turn,
            available_body_travel_m=option['available_body_travel_m'],goal_progress_m=gain,
            score=distance+gain if gain is not None else option['available_body_travel_m']))
    candidates.sort(key=lambda c:(-c['score'],-c['available_body_travel_m'],abs(c['turn_rad']),c['direction']))
    return candidates[0] if candidates else None,candidates


async def recover_navigation(target_x: float | None = None, target_y: float | None = None) -> ToolResult:
    """Try one measured exit, stop, and return a new front observation.

    Explicitly call after a blocked local action or stalled navigation. At most
    one straight BackUp (.30 m, .05 m/s) is allowed when side rotation is blocked;
    remeasure, then at most one side Spin and DriveOnHeading (<=.40 m). No retry
    loop, global route or automatic continuation of the original goal is run.

    Args:
        target_x: Optional known map target x, obtained from an authorized record
            or a tool. With target_y, biases the exit toward that original goal.
            Omit both to reuse this task's last requested global navigation goal.
        target_y: Optional known map target y; supply both coordinates or neither.

    Returns:
        JSON with moved/blocked/failed, each actual Nav2 action/status/displacement,
        scan selections, original goal/recent failure, final pose, parking result
        and a new observation (native JPEG). moved means measured translation,
        not proof the original route or task is now complete. Afterward decide
        whether to continue the goal, choose another route, or finish incomplete.
    """
    from ..task_state import CURRENT_TASK
    from ..ros_transport import cancel_tool_processes

    if (target_x is None) != (target_y is None) or any(
            v is not None and not math.isfinite(v) for v in (target_x,target_y)):
        raise ValueError('recovery_requires_finite_target_pair')
    state = CURRENT_TASK.get()
    failure = state.last_navigation_failure if state is not None else None
    target = ([target_x,target_y] if target_x is not None else
              state.navigation_goal if state is not None else None)
    if target is None and failure is not None:
        target = failure.get('result',{}).get('target')
    steps, actions, selections = [], [], []
    start_pose, final_pose = None, None
    parking, observation = None, None
    status, reason = 'blocked','no_executable_side_exit'

    async def call(name, function, arguments, timeout=20.):
        step = dict(tool_name=name,arguments=arguments)
        steps.append(step)
        operation = state.tool_hook(name,function,arguments) if state is not None else function(**arguments)
        try:
            value = await asyncio.wait_for(operation,timeout)
            content = value.content if hasattr(value,'content') else value
            step['result'] = json.loads(content) if isinstance(content,str) else content
            return value
        except BaseException as exc:
            step['error'] = type(exc).__name__
            if state is not None and state.processes:
                await cancel_tool_processes(state)
            raise

    async def move(direction,distance,speed):
        result = await call('navigate_to',navigate_to,
            dict(direction=direction,distance=distance,linear=speed),timeout=90.)
        actions.extend(result.get('actions',[]))
        return result

    async def maneuver():
        nonlocal start_pose, final_pose
        initial = await call('stop',stop,dict(enabled=False),timeout=15.)
        start_pose = final_pose = initial.get('pose')
        if initial.get('status') != 'stopped' or initial.get('motion_enabled') is not False:
            return 'failed','initial_stop_failed'
        scan = await call('check_occupation',check_occupation,{})
        choice, ranking = select_exit(scan,target)
        selections.append(dict(pose=scan['robot_pose'],navigation_options=scan['navigation_options'],
                               candidates=ranking,selected=choice))
        if choice is None and not any(scan['navigation_options'][d]['rotation_clear'] for d in SIDE_DIRECTIONS):
            rear = scan['navigation_options']['back']
            distance = min(BACK_DISTANCE_M,rear['available_body_travel_m'])
            if rear['rotation_clear'] and distance > 0 and rear['stopping_speed_m_s'] > 0:
                result = await move('back',distance,min(BACK_SPEED_M_S,rear['stopping_speed_m_s']))
                final_pose = result.get('pose',final_pose)
                if not result.get('arrived'):
                    return ('blocked' if result.get('reason') == 'no_measured_body_travel' else 'failed'), 'backup_not_completed'
                scan = await call('check_occupation',check_occupation,{})
                choice, ranking = select_exit(scan,target)
                selections.append(dict(pose=scan['robot_pose'],navigation_options=scan['navigation_options'],
                                       candidates=ranking,selected=choice))
        if choice is None:
            return 'blocked','no_executable_side_exit'
        result = await move(choice['direction'],choice['distance_m'],SIDE_SPEED_M_S)
        final_pose = result.get('pose',final_pose)
        if not result.get('arrived'):
            if result.get('reason') == 'no_measured_body_travel':
                return 'blocked','side_exit_blocked_after_turn'
            return 'failed','side_action_not_completed'
        return 'blocked','no_measured_translation'

    try:
        status, reason = await maneuver()
    except Exception as exc:
        status, reason = 'failed','tool_error:'+type(exc).__name__
    finally:
        try:
            parking = await call('stop',stop,dict(enabled=False),timeout=15.)
            final_pose = parking.get('pose',final_pose)
            if parking.get('status') != 'stopped' or parking.get('motion_enabled') is not False:
                status, reason = 'failed','final_stop_failed'
        except Exception as exc:
            parking = dict(status='failed',error=type(exc).__name__)
            status, reason = 'failed','final_stop_failed'
        try:
            observation = await call('get_observation',get_observation,dict(direction='front'))
            content = json.loads(observation.content)
            if not observation.images or content.get('pose') is None:
                status, reason = 'failed','final_observation_unavailable'
            else:
                final_pose = content['pose']
        except Exception:
            status, reason = 'failed','final_observation_unavailable'

    travel = sum(a.get('actual_distance_m',0.) for a in actions if a['action'] != 'spin')
    displacement = math.dist(start_pose[:2],final_pose[:2]) if start_pose is not None and final_pose is not None else None
    moved = max(travel,displacement or 0.) > XY_TOLERANCE_M
    if moved and status != 'failed':
        status = 'moved'
        if reason == 'no_measured_translation':
            reason = 'side_step_completed'
    report = dict(status=status,reason=reason,original_target=target,recent_failure=failure,
        start_pose=start_pose,pose=final_pose,actions=actions,steps=steps,selections=selections,
        measured_translation=moved,actual_travel_m=None if any(
            s['tool_name']=='navigate_to' and 'error' in s for s in steps) else travel,
        displacement_m=displacement,
        parking=parking,observation=json.loads(observation.content) if observation is not None else None,
        limits=dict(backup_count=1,backup_distance_m=BACK_DISTANCE_M,backup_speed_m_s=BACK_SPEED_M_S,
                    spin_count=1,forward_count=1,forward_distance_m=SIDE_DISTANCE_M))
    return ToolResult(content=json.dumps(report,ensure_ascii=False),
                      images=observation.images if observation is not None else None)

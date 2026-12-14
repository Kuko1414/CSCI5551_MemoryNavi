"""Navigate from the current pose to a map point with Nav2 speed limits."""
from __future__ import annotations

import json
import math
import sys
from typing import Literal

if __name__ != '__main__':
    from ..ros_transport import run_ros_json
    from .motion_geometry import compute_path, local_target, read_motion_geometry, standpoint_free, XY_TOLERANCE_M, YAW_TOLERANCE_RAD
    from .body_geometry import read_body_scan
    from .get_observation import _spin_ros
else:
    from motion_geometry import compute_path, local_target, read_motion_geometry, standpoint_free, XY_TOLERANCE_M, YAW_TOLERANCE_RAD
    from body_geometry import read_body_scan
    from get_observation import _spin_ros


async def navigate_to(
    x: float | None = None, y: float | None = None,
    linear: float = .15, angular: float = .4, reverse: bool = False,
    direction: Literal['front', 'front_left', 'left', 'back_left', 'back',
                       'back_right', 'right', 'front_right'] | None = None,
    distance: float = .4,
    photo_step: Literal['closer', 'farther'] | None = None,
) -> dict:
    """Navigate from the robot's current position to a map point, then stop.

    Use approach_target first for an authorized object, including in another room.

    Args:
        x: Optional known map x coordinate, from a recorded location or user input.
        y: Optional known map y coordinate. For exploration use direction instead.
        linear: Positive maximum forward speed in metres per second.
        angular: Positive maximum turning speed in radians per second.
        reverse: Set true for straight reverse; the tool computes the rear target.
        direction: Relative exploration direction. The tool calculates coordinates
            from the actual current pose. This local mode uses current lidar
            and the whole body, then Nav2 Spin/DriveOnHeading/BackUp; it does
            not require a static-map route. Known x/y uses global Nav2 planning.
            back reverses without turning. No coordinates are needed in this mode.
        photo_step: For a photo task, use "closer" when the target is too small,
            or "farther" when cropped. One straight 0.20 m adjustment per task.
            Supply this alone. The tool returns a fresh front view after stopping.
        distance: Desired local step in metres, default .4, capped at .6 m.

    Returns:
        The actual navigation result after stopping: arrived, Nav2 status
        (4 succeeded, 5 cancelled, 6 aborted), start_pose, target, final pose,
        distance_to_target_m and observation_id. Structured tasks also receive
        a fresh front view after waypoint navigation or a failed movement.
        goal_occupied means the robot's footprint at the requested pose meets
        an obstacle on the live costmap. If the task calls for an alternative, use a
        reachable nearby viewpoint and report the original waypoint as incomplete.
        An aborted waypoint is checked against the live planner before retrying.
        If it still returns no_path, choose another waypoint or finish incomplete.
        Nav2 plans the path and adjusts
        linear/angular velocity within the requested limits. Normal navigation
        finishes facing the destination; reverse keeps the current heading.
        Local distance is clipped to the current measured body sweep; speed
        uses the configured braking model. No fixed clearance threshold or
        automatic retreat is added. Nav2 reports its actual action result.
    """
    from ..task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    straight_step = (reverse or direction in ('front', 'back')
                     or (direction is None and (x is None or y is None)))
    if state and state.photo_step_used and (photo_step or straight_step):
        return dict(arrived=False, status='photo_step_already_used',
                    reason='Inspect the last stopped image and report what you can identify.')
    if photo_step is not None:
        if state is None or x is not None or y is not None or direction is not None or reverse:
            return dict(arrived=False, status='use_photo_step_alone')
        state.photo_step_used = True
        direction = 'back' if photo_step == 'farther' else 'front'
        distance = .20
    waypoint = x is not None and y is not None and direction is None and not reverse
    if state and state.memory_view and waypoint:
        # A model can copy an object center from its view into this older waypoint tool.
        # Return the matching authorized ID so the next action uses the B3 planner.
        view = state.memory_view
        for rid in view.selected:
            for obj in view.store.rooms[rid]['objects']:
                if math.dist(obj['position'][:2], (x, y)) <= .015:
                    return dict(arrived=False, status='object_center', object_id=obj['id'],
                                reason='Use approach_target with this object_id to compute a free standpoint.')
    payload = {
        'x': x, 'y': y, 'linear': linear, 'angular': angular, 'reverse': reverse,
        'direction': direction, 'distance': distance,
    }
    previous = state.context.failed_waypoints.get((x, y)) if state and waypoint else None
    if previous:
        payload['verify_path'] = True
        if previous['status'] not in ('goal_occupied', 'no_path'):
            payload['failed_poses'] = [pose for pose in (previous.get('start_pose'), previous.get('pose')) if pose]
    result = await run_ros_json('agent/tools/navigate_to.py', payload)
    if state and (photo_step or waypoint or not result.get('arrived')) and result.get('status') != 'no_new_route_evidence':
        from .get_observation import get_observation
        frame = await state.tool_hook('get_observation', get_observation, {'direction': 'front'})
        observation = json.loads(frame.content)
        result['observation'] = observation
        pose = observation.get('pose')
        if pose is not None:
            result.update(pose=pose, observation_id=observation.get('observation_id'))
            if result.get('target') is not None:
                distance_to_target = math.dist(pose[:2], result['target'])
                result['distance_to_target_m'] = distance_to_target
                result['arrived'] = result.get('arrived', False) and distance_to_target <= XY_TOLERANCE_M
    if state and waypoint:
        if result.get('arrived'):
            state.context.failed_waypoints.pop((x, y), None)
        elif result.get('status') != 'no_new_route_evidence':
            state.context.failed_waypoints[x, y] = dict(target=[x, y], status=result.get('status'),
                reason=result.get('reason'), start_pose=result.get('start_pose'), pose=result.get('pose'))
    return result


from spatial_memory.execution_timing import measured_motion, execution_phase


@measured_motion
def _reverse_ros(client, distance, speed, cancelled=lambda:False):
    from nav2_msgs.action import BackUp
    from rclpy.action import ActionClient

    action = ActionClient(client, BackUp, '/backup')
    handle = None
    try:
        action.wait_for_server(timeout_sec=5.)
        goal = BackUp.Goal()
        goal.target.x = float(distance)
        goal.speed = float(speed)
        goal.time_allowance.sec = 30
        client.set_motion(True)
        handle = client.wait(action.send_goal_async(goal), 5.)
        result = client.wait(handle.get_result_async(), 35.,cancelled,simulation_time=True)
        return {'status': result.status, 'arrived': result.status == 4}
    finally:
        client.stop()
        if handle is not None:
            client.wait(handle.cancel_goal_async(), 3.)
        action.destroy()


@measured_motion
def _forward_ros(client, distance, speed):
    from nav2_msgs.action import DriveOnHeading
    from rclpy.action import ActionClient

    action = ActionClient(client, DriveOnHeading, '/drive_on_heading')
    handle = None
    try:
        action.wait_for_server(timeout_sec=5.)
        goal = DriveOnHeading.Goal()
        goal.target.x, goal.speed = float(distance), float(speed)
        goal.time_allowance.sec = math.ceil(distance/speed)+5
        client.set_motion(True)
        handle = client.wait(action.send_goal_async(goal), 5.)
        response = client.wait(handle.get_result_async(), goal.time_allowance.sec+10.,simulation_time=True)
        return dict(status=response.status, arrived=response.status == 4)
    finally:
        client.stop()
        if handle is not None:
            client.wait(handle.cancel_goal_async(), 3.)
        action.destroy()


def _local_ros(client, start, computation, linear):
    from room_memory.ros_client import pose_xyyaw

    reverse = computation['reverse']
    actions = []
    if not reverse:
        turn = math.atan2(computation['target'][1]-start[1], computation['target'][0]-start[0])-start[2]
        turn = math.atan2(math.sin(turn), math.cos(turn))
        if abs(turn) > YAW_TOLERANCE_RAD:
            rotation = _spin_ros(client, turn)
            actions.append(dict(action='spin', nav2_status=rotation['status'], start_pose=start,
                                requested_turn_rad=turn))
            if rotation['status'] != 4:
                return {**rotation,'arrived':False,'reason':rotation.get('reason','nav2_spin_not_completed'),
                        'actions':actions}, computation, linear
    pose = pose_xyyaw(client.await_stationary(client.get_clock().now().nanoseconds).pose)
    if actions:
        actions[-1].update(pose=pose, actual_distance_m=math.dist(start[:2],pose[:2]),
            actual_turn_rad=math.atan2(math.sin(pose[2]-start[2]),math.cos(pose[2]-start[2])))
    body, scan = read_body_scan(client)
    sweep = body.options(scan, pose, computation['planned_distance_m'])['back' if reverse else 'front']
    distance = sweep['planned_distance_m']
    computation = {**computation, 'target':sweep['target'], 'planned_distance_m':distance,
                   'body_sweep':sweep, 'reason':'current_lidar_body_sweep'}
    linear = min(linear, sweep['stopping_speed_m_s'])
    if distance == 0.:
        return dict(status=6,arrived=False,reason='no_measured_body_travel',actions=actions), computation, linear
    result = _reverse_ros(client,distance,linear) if reverse else _forward_ros(client,distance,linear)
    actions.append(dict(action='backup' if reverse else 'drive_on_heading',nav2_status=result['status'],
                        start_pose=pose,requested_distance_m=distance,linear_m_s=linear))
    return {**result,'actions':actions}, computation, linear


def _goal_occupied(client, goal):
    return not standpoint_free(read_motion_geometry(client), goal)


def navigate_ros(x=None, y=None, linear=.15, angular=.4, reverse=False, direction=None, distance=.4,
                 verify_path=False, failed_poses=()):
    import rclpy
    from rcl_interfaces.msg import Parameter as ParameterMessage
    from rcl_interfaces.srv import GetParameters, SetParameters
    from rclpy.parameter import Parameter
    from room_memory.ros_client import RosClient, pose_xyyaw

    rclpy.init()
    client = RosClient('agno_navigation')
    client.stop()
    initial = client.observe()
    start = pose_xyyaw(initial.pose)
    settings = [
        ('/controller_server', [
            Parameter('FollowPath.desired_linear_vel', value=float(linear)),
            Parameter('FollowPath.rotate_to_heading_angular_vel', value=float(angular)),
            Parameter('general_goal_checker.xy_goal_tolerance', value=XY_TOLERANCE_M),
            Parameter('general_goal_checker.yaw_goal_tolerance', value=YAW_TOLERANCE_RAD),
        ]),
        ('/velocity_smoother', [
            Parameter('max_velocity', value=[float(linear), 0., float(angular)]),
            Parameter('min_velocity', value=[-float(linear), 0., -float(angular)]),
        ]),
    ]
    previous = []
    computation = {}
    local = direction is not None or reverse or x is None or y is None
    try:
        if local:
            requested = math.dist(start[:2], [x,y]) if reverse and x is not None and y is not None else distance
            computation = local_target(start,'back' if reverse else direction or 'front',requested)
            x, y = computation['target']
            reverse = computation['reverse']
            settings = settings[1:]  # Native behaviors share the velocity smoother.
        for node, parameters in settings:
            reader = client.create_client(GetParameters, node + '/get_parameters')
            writer = client.create_client(SetParameters, node + '/set_parameters')
            names = [parameter.name for parameter in parameters]
            values = client.service(reader, GetParameters.Request(names=names)).values
            previous.append((writer, [ParameterMessage(name=name,value=value) for name,value in zip(names,values)]))
            client.service(writer, SetParameters.Request(parameters=[p.to_parameter_msg() for p in parameters]))
        if local:
            try:
                result, computation, linear = _local_ros(client,start,computation,linear)
            except (TimeoutError, RuntimeError) as exc:
                result = dict(status='error', arrived=False, reason=str(exc))
            x,y = computation['target']
        else:
            tree = '/project/configs/navigate_body.xml'
            goal_yaw = math.atan2(y-start[1],x-start[0])
            try:
                if _goal_occupied(client, [x, y, goal_yaw]):
                    result = dict(status='goal_occupied', arrived=False, reason='collision_point')
                elif any(math.dist(start[:2], pose[:2]) <= XY_TOLERANCE_M for pose in failed_poses):
                    result = dict(status='no_new_route_evidence', arrived=False,
                                  reason='Current position matches the previous failed attempt. Recover locally, choose a new waypoint, or finish incomplete.')
                elif verify_path and not compute_path(client, start, (x, y)):
                    result = dict(status='no_path', arrived=False, reason='aborted_waypoint_still_has_no_path')
                else:
                    with execution_phase(client):
                        result = client.navigate([x,y,goal_yaw],behavior_tree=tree,simulation_time=True)
            except (TimeoutError, RuntimeError) as exc:
                result = dict(status='error', arrived=False, reason=str(exc))
        obs = client.await_stationary(client.get_clock().now().nanoseconds) if local else client.observe()
        pose = pose_xyyaw(obs.pose)
        if result.get('actions') and 'pose' not in result['actions'][-1]:
            action = result['actions'][-1]
            action.update(pose=pose,actual_distance_m=math.dist(action['start_pose'][:2],pose[:2]),
                actual_turn_rad=math.atan2(math.sin(pose[2]-action['start_pose'][2]),
                                          math.cos(pose[2]-action['start_pose'][2])))
        distance_to_target = math.hypot(x - pose[0], y - pose[1])
        result['arrived'] = result['arrived'] and distance_to_target <= XY_TOLERANCE_M
    finally:
        for remote, parameters in previous:
            client.service(remote, SetParameters.Request(parameters=parameters))
        client.close()
        rclpy.shutdown()
    return {
        **result, 'start_pose': start, 'target': [x, y], 'pose': pose,
        'motion_feedback': dict(action='stop',commanded_velocity=dict(linear=0.,angular=0.),
                               observed_velocity=dict(linear=obs.velocity.linear.x,angular=obs.velocity.angular.z)),
        'geometry': computation,
        'execution_mode': 'nav2', 'tool_collision_checks': True,
        'navigation_mode': 'lidar_local' if local else 'global_route',
        'reverse': reverse,
        'speed_limits': {'linear': linear, 'angular': angular},
        'distance_to_target_m': distance_to_target,
        'frame_id': 'map', 'observation_id': obs.observation_id,
    }


if __name__ == '__main__':
    print(json.dumps(navigate_ros(**json.load(sys.stdin))))

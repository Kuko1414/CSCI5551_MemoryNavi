"""Agno observation tool and its ROS execution entry point."""
from __future__ import annotations

import base64
import json
import math
import sys
from typing import Literal

if __package__:
    from .body_geometry import read_body_scan, scan_points
    from .observation_geometry import store_observation, observation_image_bytes
else:
    from body_geometry import read_body_scan, scan_points
    from observation_geometry import store_observation, observation_image_bytes

if __package__:
    from agno.media import Image
    from agno.tools.function import ToolResult

    from ..ros_transport import run_ros_json


OBSERVATION_ANGLE_DEG = 60
DIRECTION_ANGLES = {
    'front': 0,
    'left': OBSERVATION_ANGLE_DEG,
    'right': -OBSERVATION_ANGLE_DEG,
}

async def get_observation(direction: Literal['front', 'left', 'right', 'doorway']) -> ToolResult:
    """Observe the front/one side, or look both ways before crossing a doorway.

    Args:
        direction: Choose front, left, or right, relative to the heading at the
            start of this call: front 0 degrees, left +60 degrees, right -60
            degrees. Nav2 Spin executes the turn and the tool returns the actual
            pose and rotation result. An interrupted turn still
            returns the current camera frame; rotation.completed will be false.
            doorway observes left and right relative to the SAME starting yaw,
            then requests a return to that yaw. Use before crossing a doorway
            from an open approach position. Read each frame's actual pose and
            heading_restored; the fixed camera requires the whole robot to turn.
            Use the returned observation_id with pose_projection(bbox=...,
            observation_id=...) to measure a selected object's visible surface
            using this exact frame's aligned depth. Boxes use 0..1000 coordinates.
    """
    result = await run_ros_json('agent/tools/get_observation.py', direction)
    if result.get('status')=='error':return ToolResult(content=json.dumps(result))
    if 'frames' in result:
        images = [Image(content=base64.b64decode(frame.pop('image')),mime_type='image/jpeg')
                  for frame in result['frames']]
        return ToolResult(content=json.dumps(result),images=images)
    return ToolResult(
        content=json.dumps({key: value for key, value in result.items() if key != 'image'}),
        images=[Image(content=base64.b64decode(result['image']), mime_type='image/jpeg')],
    )


from spatial_memory.execution_timing import measured_motion


def _spin_ros(client, turn):
    if abs(turn) < 1e-5:
        return {'status': 4}
    body, scan = read_body_scan(client)
    if not body.rotation_clear(scan_points(scan), turn):
        return {'status': 'collision_point', 'reason': 'rotation_sweep_occupied'}
    return _execute_spin_ros(client, turn)


@measured_motion
def _execute_spin_ros(client, turn):
    from nav2_msgs.action import Spin
    from rclpy.action import ActionClient

    spin = ActionClient(client, Spin, '/spin')
    handle = None
    try:
        spin.wait_for_server()
        goal = Spin.Goal()
        goal.target_yaw = turn
        goal.time_allowance.sec = 30
        client.set_motion(True)
        handle = client.wait(spin.send_goal_async(goal), 5.)
        return dict(status=client.wait(handle.get_result_async(), 35., simulation_time=True).status)
    finally:
        client.stop()
        if handle is not None:
            client.wait(handle.cancel_goal_async(),3.)
        spin.destroy()


def _frame(client, direction, start, turn, status, reason):
    from room_memory.ros_client import pose_xyyaw
    obs = client.await_stationary(client.get_clock().now().nanoseconds)
    pose = pose_xyyaw(obs.pose)
    metadata=store_observation(obs, client.observation_metadata(obs))
    actual_turn = math.atan2(math.sin(pose[2]-start[2]), math.cos(pose[2]-start[2]))
    jpeg = observation_image_bytes(metadata)
    return {
        'direction': direction,
        'yaw': pose[2], 'start_pose': start, 'pose': pose,
        'rotation': {'requested_delta_rad': turn, 'actual_delta_rad': actual_turn,
                     'status': status, 'completed': not turn or status == 4, 'reason': reason},
        'execution_mode': 'nav2', 'tool_collision_checks': bool(turn),
        'observation_id': obs.observation_id,
        'image_id': metadata['image_id'], 'capture_session_id': metadata['capture_session_id'],
        'episode': obs.episode, 'stamp': metadata['stamp'],
        'frame_id': metadata['frame_id'], 'width': metadata['width'], 'height': metadata['height'],
        'image_order': [direction],
        'image': base64.b64encode(jpeg).decode(),
    }


def capture_ros(direction):
    import rclpy
    from room_memory.ros_client import RosClient,pose_xyyaw

    rclpy.init()
    client = RosClient('agno_observation')
    try:
        client.stop()
        initial = client.observe()
        start = pose_xyyaw(initial.pose)
        def blocked_frame(pose, turn):
            frame = _frame(client, 'front', pose, turn, 'collision_point', 'rotation_sweep_occupied')
            return dict(frame, status='collision_point', reason='rotation_sweep_occupied',
                        requested_direction=direction)

        if direction != 'doorway':
            turn = math.radians(DIRECTION_ANGLES[direction])
            status = _spin_ros(client,turn)['status'] if turn else None
            if status == 'collision_point':
                return blocked_frame(start, turn)
            reason = 'no_turn_requested' if not turn else 'completed' if status == 4 else 'spin_not_completed'
            return _frame(client,direction,start,turn,status,reason)
        frames = []
        for side in ['left','right']:
            current = pose_xyyaw(client.observe().pose)
            requested_yaw = start[2]+math.radians(DIRECTION_ANGLES[side])
            turn = math.atan2(math.sin(requested_yaw-current[2]),math.cos(requested_yaw-current[2]))
            status = _spin_ros(client,turn)['status']
            if status == 'collision_point':
                return blocked_frame(current, turn)
            frame = _frame(client,side,current,turn,status,'completed' if status == 4 else 'spin_not_completed')
            frame['reference_yaw'] = start[2]
            frame['requested_view_yaw'] = requested_yaw
            frames.append(frame)
        current = pose_xyyaw(client.observe().pose)
        turn = math.atan2(math.sin(start[2]-current[2]),math.cos(start[2]-current[2]))
        status = _spin_ros(client,turn)['status']
        if status == 'collision_point':
            return blocked_frame(current, turn)
        final = client.await_stationary(client.get_clock().now().nanoseconds)
        pose = pose_xyyaw(final.pose)
        error = math.atan2(math.sin(pose[2]-start[2]),math.cos(pose[2]-start[2]))
        return dict(direction=direction,start_pose=start,pose=pose,frames=frames,
                    image_order=['left','right'],heading_restored=status == 4 and abs(error) <= .05,
                    restoration=dict(status=status,yaw_error_rad=error),
                    observation_id=final.observation_id,execution_mode='nav2',tool_collision_checks=True)
    finally:
        client.close()
        rclpy.shutdown()


if __name__ == '__main__':
    try:result=capture_ros(json.load(sys.stdin))
    except (ValueError,TimeoutError) as exc:result={'status':'error','error':str(exc)}
    print(json.dumps(result))

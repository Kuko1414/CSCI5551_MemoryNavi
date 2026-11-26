"""Stop through the simulator's motor-enable service and report its state."""
from __future__ import annotations

import asyncio
import json
import sys
from typing import Literal

if __name__ != '__main__':
    from ..ros_transport import run_ros_json
    from .publish_velocity import pause_velocity


ROS_COMMAND = """\
source /opt/ros/humble/setup.bash
source /project/ros2_ws/install/setup.bash
export ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml
export RCUTILS_LOGGING_USE_STDOUT=0
exec /usr/bin/python3 agent/tools/stop.py
"""


async def stop(enabled: bool = False, finish: bool = False, report: str = '',
               outcome: Literal['completed', 'incomplete'] = 'incomplete',
               observation_id: int | None = None, image_id: str | None = None) -> dict:
    """Set the bottom-level motor-enable flag and report pose and velocity.

    Args:
        enabled: Pass false to stop directly at the motors. This is the
            /set_motion_enabled flag; true releases the motion disable.
        finish: True only when ending the entire task, including an honest
            incomplete/blocked result. False for initial or intermediate stops.
        report: Final report when finish=True, including actual visual frame,
            measured target distance, completion and any unmet requirements.
        outcome: Explicit completed or incomplete declaration; defaults incomplete.
        observation_id: Confirmation frame already seen after the last movement.
        image_id: Preferred unique image ID of that confirmation frame.
            If the task specifies a target distance, the cited frame needs
            a measurement from approach_target or pose_projection.

    Returns:
        Motion-enable state, stationary pose, measured velocity and observation
        ID. Continuous velocity publication is paused without publishing a new
        velocity command. Stopping also cancels active Nav2 navigation and backup.
        An accepted finish ends the Agno run after the actual stop. A rejected
        confirmation leaves the task open with the robot stopped.
    """
    if finish and enabled:
        raise ValueError('finish_requires_disabled_motion')
    if outcome not in ('completed', 'incomplete'):
        raise ValueError('invalid_finish_outcome')
    await pause_velocity()
    result = await run_ros_json('agent/tools/stop.py', ROS_COMMAND, enabled)
    if finish and result.get('status') == 'stopped' and result.get('motion_enabled') is False:
        from ..task_state import CURRENT_TASK
        state = CURRENT_TASK.get()
        if state is not None:
            rejection = await state.record_finish(result, outcome, observation_id, image_id, report)
            if rejection is not None:
                return {**result, 'task_finished': False, **rejection}
            observation_id = state.finish['confirmation_observation_id']
            image_id = state.finish['confirmation_image_id']
            if state.finish['completion_evidence'] is not None:
                result['completion_evidence'] = state.finish['completion_evidence']
        result.update(task_finished=True, report=report, outcome=outcome,
                      confirmation_observation_id=observation_id, confirmation_image_id=image_id)
    return result


def finish_stop(fc):
    """Use Agno's native per-call stop flag after the motor command completes."""
    finished = isinstance(fc.result, dict) and fc.result.get('task_finished') is True
    fc.function.stop_after_tool_call = finished
    fc.function.show_result = finished


def stop_function(entrypoint=stop):
    from agno.tools.function import Function
    function = Function.from_callable(entrypoint)
    function.post_hook = finish_stop
    return function


def stop_ros(enabled):
    import rclpy
    from action_msgs.srv import CancelGoal
    from room_memory.ros_client import RosClient, pose_xyyaw
    from spatial_memory.execution_timing import execution_phase

    rclpy.init()
    client = RosClient('agno_stop')
    try:
        try:
            client.set_motion(enabled)
        except TimeoutError:
            if enabled:
                raise
            client.set_motion(False)
        if not enabled:
            for action in ('/navigate_to_pose', '/backup', '/drive_on_heading', '/spin'):
                cancel = client.create_client(CancelGoal, action + '/_action/cancel_goal')
                try:
                    client.service(cancel, CancelGoal.Request())
                except TimeoutError:
                    client.service(cancel, CancelGoal.Request())
                finally:
                    client.destroy_client(cancel)
        with execution_phase(client, 'settling'):
            obs = client.await_stationary(client.get_clock().now().nanoseconds)
        return {
            'status': 'enabled' if enabled else 'stopped',
            'motion_enabled': enabled,
            'pose': pose_xyyaw(obs.pose),
            'velocity': {'linear': obs.velocity.linear.x, 'angular': obs.velocity.angular.z},
            'observation_id': obs.observation_id,
            'episode': obs.episode,
            'capture_session_id': client.observation_metadata(obs)['capture_session_id'],
        }
    finally:
        client.close()
        rclpy.shutdown()


if __name__ == '__main__':
    print(json.dumps(stop_ros(json.load(sys.stdin))))

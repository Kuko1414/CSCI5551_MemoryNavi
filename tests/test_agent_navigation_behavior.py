"""Replay native tool calls while substituting model output and ROS responses."""
import asyncio
from base64 import b64encode
from contextlib import nullcontext
from importlib import import_module
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import httpx
import pytest


SNAPSHOT = Path(__file__).parent / 'fixtures' / 'spatial_memory_v2'
OBJECT_ID = 'odd191696e15e'


@pytest.mark.parametrize(('content', 'reason'), [(None, 'empty_response'),
                                                ('I am done.', 'missing_native_tool_call')])
def test_terminal_response_without_native_call_is_repaired(tmp_path, content, reason):
    from agent.task_state import AuditTransport, TaskResult, TaskState
    from evaluation.contracts import RunLimits

    state = TaskState(TaskResult('run', 'session', 'task_only', artifact_dir=str(tmp_path / 'run')),
                      RunLimits(max_requests=3))
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={'choices': [{
            'finish_reason': 'stop', 'message': {'content': content, 'tool_calls': None},
        }]})

    async def exercise():
        transport = AuditTransport(state, transport=httpx.MockTransport(respond))
        async with httpx.AsyncClient(transport=transport) as client:
            await client.post('http://model.invalid/v1/chat/completions',
                              json={'messages': [{'role': 'user', 'content': 'Find the marker.'}]})

    asyncio.run(exercise())
    assert state.meter.requests == len(requests) == 2
    assert 'previous response did not execute a tool' in requests[1]['messages'][0]['content']
    events = [json.loads(line) for line in (state.root / 'events.jsonl').read_text().splitlines()]
    assert [e['reason'] for e in events if e['event'] == 'tool_format_repair'] == [reason]


@pytest.mark.parametrize(('policy', 'completed'), [
    ('task_only', True), ('complete', True), ('selective', True), ('selective', False),
])
def test_navigation_feedback_and_finish_repair(monkeypatch, tmp_path, policy, completed):
    pytest.importorskip('agno')
    from agent import runner
    from agent.task_state import CURRENT_TASK

    jpeg = b64encode(next(SNAPSHOT.rglob('rgb.jpg')).read_bytes()).decode()
    capture_count = 0
    pose = [.5, 1., 0.]
    requests = []

    async def no_velocity():
        pass

    async def ros(script, command, payload):
        nonlocal capture_count, pose
        state = CURRENT_TASK.get()
        if script.endswith('get_observation.py'):
            capture_count += 1
            return dict(image_id=f'image-{capture_count}', image=jpeg, observation_id=capture_count,
                        direction='front', pose=pose, capture_session_id='session', episode=1)
        if script.endswith('stop.py'):
            return dict(status='stopped', motion_enabled=False, observation_id=capture_count + 1,
                        pose=pose, capture_session_id='session', episode=1)
        state.motion_generation += 1
        if script.endswith('robot_geometry.py'):
            return dict(status=6, arrived=False, reason='nav2_goal_not_reached',
                        goal_pose=[1.3, 1., 0.], yaw_error_rad=.42)
        if len(requests) == 1:
            return dict(status=6, arrived=False, reason='no_path', pose=pose)
        assert state.last_navigation_failure['tool'] == first_action
        if first_action == 'approach_target':
            assert state.last_navigation_failure['result']['goal_pose'] == [1.3, 1., 0.]
        pose = [1.3, 1., 0.]
        return dict(status=4, arrived=True, pose=pose)

    recovery = import_module('agent.tools.recover_navigation')

    async def scan():
        return dict(robot_pose=pose, navigation_options={
            direction: {'rotation_clear': True} for direction in recovery.SIDE_DIRECTIONS
        })

    def choose_exit(scan, target):
        assert target == [1.3, 1.]
        return (dict(direction='left', distance_m=.4) if completed else None), []

    first_action = 'navigate_to' if policy == 'task_only' else 'approach_target'
    first_args = dict(x=.6, y=1.) if policy == 'task_only' else dict(object_id=OBJECT_ID)
    completion = dict(enabled=False, finish=True, outcome='completed', report='Marker confirmed.')
    next_call = ('recover_navigation', {}) if policy == 'selective' else ('navigate_to', dict(x=1.3, y=1.))
    calls = [
        (first_action, first_args),
        next_call,
        ('stop', {**completion, 'image_id': 'image-1'}),
        ('stop', {**completion, 'image_id': 'image-3'} if completed else
         dict(enabled=False, finish=True, outcome='incomplete', report='No accessible view of the target.')),
    ]

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        index = len(requests) - 1
        tool, arguments = calls[index]
        function = dict(name=tool, arguments=json.dumps(arguments))
        call = dict(id=f'call-{index}', type='function', function=function)
        message = dict(role='assistant', content=None, tool_calls=[call])
        return httpx.Response(200, json=dict(
            id=f'replay-{index}', object='chat.completion', created=0, model='qwen3.6-35b-a3b',
            choices=[dict(index=0, finish_reason='tool_calls', message=message)],
            usage=dict(prompt_tokens=100, completion_tokens=10, total_tokens=110)))

    class ReplayTransport(runner.AuditTransport):
        def __init__(self, state):
            super().__init__(state, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(runner, 'AuditTransport', ReplayTransport)
    monkeypatch.setenv('QWEN_MODEL', 'qwen3.6-35b-a3b')
    monkeypatch.setenv('QWEN_BASE_URL', 'http://model.invalid/v1')
    monkeypatch.setenv('QWEN_API_KEY', 'local-replay-key')
    monkeypatch.delenv('ROOM_MEMORY_PHASE2_PROFILE', raising=False)
    for name in ('get_observation', 'navigate_to', 'approach_target', 'stop'):
        monkeypatch.setattr(import_module(f'agent.tools.{name}'), 'run_ros_json', ros)
    for name in ('get_observation', 'navigate_to'):
        monkeypatch.setattr(import_module(f'agent.tools.{name}'), 'stop_velocity', no_velocity)
    monkeypatch.setattr(import_module('agent.tools.stop'), 'pause_velocity', no_velocity)
    monkeypatch.setattr(recovery, 'check_occupation', scan)
    monkeypatch.setattr(recovery, 'select_exit', choose_exit)

    result = asyncio.run(runner.astart_task(
        'Find the synthetic marker and confirm it after stopping.',
        policy=policy, snapshot_path=SNAPSHOT, artifact_dir=tmp_path,
        limits={'max_requests': 4, 'wall_seconds': 30, 'online_seconds': 30},
    ))

    assert result.status == ('completed' if completed else 'incomplete')
    assert result.termination_reason == 'explicit_finish'
    assert result.confirmation_image_id == ('image-3' if completed else None)
    assert result.model_requests == 4 and capture_count == 3
    assert sum(request['prompt_tokens'] for request in result.usage) == 400
    assert result.cleanup_stop['status'] == 'stopped'
    for request in requests:
        assert request['max_completion_tokens'] == 32768
        assert request['chat_template_kwargs']['enable_thinking'] is False
    first_system = requests[0]['messages'][0]['content']
    memory = json.loads(first_system.split('<room_memory>\n')[1].split('\n</room_memory>')[0])
    if policy == 'task_only':
        assert 'named_object_candidate' not in memory
        assert memory['semantic_memory']['rooms'] == []
    elif 'named_object_candidate' in memory:
        assert memory['named_object_candidate']['id'] == OBJECT_ID
    else:
        assert policy == 'complete'
    tool_records = (json.loads(p.read_text()) for p in sorted(
        (Path(result.artifact_dir) / 'tools').glob('*.json')))
    first_call = next(row for row in tool_records if row['tool_name'] in ('approach_target', 'navigate_to'))
    assert first_call['tool_name'] == first_action and first_call['arguments'] == first_args
    for request_index, expected_image in [(1, 'image-2'), (2, 'image-3'), (3, 'image-3')]:
        system = requests[request_index]['messages'][0]['content']
        progress = json.loads(system.split('<task_progress>\n')[1].split('\n</task_progress>')[0])
        assert progress['current_observation_ids'] == [expected_image]
        assert progress['budget_remaining']['requests_after_this'] == 3 - request_index
        if request_index == 1:
            assert progress['last_navigation']['tool'] == first_action
            assert progress['last_navigation']['arrived'] is False
        if request_index == 2 and policy == 'selective':
            assert progress['last_navigation']['tool'] == 'recover_navigation'
            assert progress['last_navigation']['status'] == ('moved' if completed else 'blocked')
    last_tools = [m['content'] for m in requests[-1]['messages'] if m['role'] == 'tool']
    assert any('invalid_confirmation' in content for content in last_tools)


@pytest.mark.parametrize('enabled', [False, True])
def test_stop_retries_a_timed_out_disable(monkeypatch, enabled):
    pytest.importorskip('agno')
    from agent.tools.stop import stop_ros
    from spatial_memory import execution_timing

    client = Mock()
    client.set_motion.side_effect = [TimeoutError('ros_operation_timeout'), None]
    client.await_stationary.return_value = SimpleNamespace(
        pose=(0., 0., 0.), observation_id=5, episode=2,
        velocity=SimpleNamespace(linear=SimpleNamespace(x=0.), angular=SimpleNamespace(z=0.)),
    )
    client.observation_metadata.return_value = {'capture_session_id': 'test-session'}
    monkeypatch.setitem(sys.modules, 'rclpy', Mock())
    monkeypatch.setitem(sys.modules, 'action_msgs.srv', SimpleNamespace(CancelGoal=Mock()))
    monkeypatch.setitem(sys.modules, 'room_memory.ros_client', SimpleNamespace(
        RosClient=Mock(return_value=client), pose_xyyaw=lambda pose: pose,
    ))
    monkeypatch.setattr(execution_timing, 'execution_phase', lambda *_: nullcontext())

    if enabled:
        with pytest.raises(TimeoutError, match='ros_operation_timeout'):
            stop_ros(enabled)
        client.set_motion.assert_called_once_with(True)
    else:
        result = stop_ros(enabled)
        assert client.set_motion.call_args_list == [call(False), call(False)]
        assert result['status'] == 'stopped' and not result['motion_enabled']


def test_occupied_waypoint_remains_in_context_after_recovery():
    pytest.importorskip('agno')
    from agent.context_window import ContextWindow

    context = ContextWindow('run')
    goal = [-7.35, -4.0]
    context.failed_waypoints[tuple(goal)] = dict(target=goal, status='goal_occupied')
    context.register('recover_navigation', dict(status='moved', pose=[-8.0, -3.6, 0.0]), [])
    _, audit = context.assemble({'messages': []}, requests_completed=2,
                                motion_generation=1, budget_remaining={})
    assert audit['progress']['failed_waypoints'] == [{'target': goal, 'status': 'goal_occupied'}]
    assert audit['progress']['last_navigation']['status'] == 'moved'


@pytest.mark.parametrize('measured_object', [OBJECT_ID, 'another-object'])
def test_reuse_distance_only_for_matching_authorized_object(tmp_path, measured_object):
    from agno.media import Image
    from agno.tools.function import ToolResult
    from agent.task_state import TaskResult, TaskState
    from evaluation.contracts import RunLimits
    from spatial_memory.memory import MemoryView
    from spatial_memory.snapshot import Snapshot

    task = 'Find the synthetic marker within 75 cm of its horizontal boundary.'
    state = TaskState(TaskResult('run', 'session', 'selective', artifact_dir=str(tmp_path / 'run')),
                      RunLimits())
    state.completion_distance_m = .75
    state.memory_view = MemoryView(Snapshot(SNAPSHOT), 'selective', task, [.5, 1., 0.])
    frame = dict(image_id='current-image', observation_id=3, capture_session_id='capture', episode=1)
    jpeg = next(SNAPSHOT.rglob('rgb.jpg')).read_bytes()
    state.register_images(ToolResult(content=json.dumps(frame),
                          images=[Image(content=jpeg, mime_type='image/jpeg')]), 'get_observation')
    projection = dict(image_id=frame['image_id'], distance_m=.83, bbox=[100, 100, 800, 800],
                      crop={'roi_pixels': [0, 0, 2, 2]})
    state.register_images(ToolResult(content=json.dumps(projection), images=[
        Image(content=jpeg, mime_type='image/jpeg'), Image(content=jpeg, mime_type='image/jpeg'),
    ]), 'pose_projection')
    state.sent_images.add(frame['image_id'])
    state.approach_measurement = dict(image_id=frame['image_id'], object_id=measured_object,
                                      distance_m=.61, source='memory_boundary')
    verified = []

    async def verify(slots):
        verified.extend(slots)
        return dict(verdict='confirmed', evidence='The synthetic marker is visible.')

    state.verify_target = verify
    stop_result = dict(frame, status='stopped', motion_enabled=False)
    rejection = asyncio.run(state.record_finish(stop_result, 'completed', None,
                                                frame['image_id'], 'Marker confirmed.'))
    if measured_object == OBJECT_ID:
        assert rejection is None and len(verified) == 1
        assert state.finish['completion_evidence']['distance_m'] == .61
        assert state.finish['completion_evidence']['source'] == 'memory_boundary'
    else:
        assert rejection['finish_rejected'] == 'target_distance_exceeded'
        assert rejection['completion_evidence']['source'] == 'projected_surface'
        assert state.finish is None and not verified


def test_only_previously_aborted_waypoint_is_rechecked(monkeypatch, tmp_path):
    pytest.importorskip('agno')
    from agno.tools.function import ToolResult
    from agent.task_state import CURRENT_TASK, TaskResult, TaskState
    from evaluation.contracts import RunLimits

    navigation = import_module('agent.tools.navigate_to')
    observation = import_module('agent.tools.get_observation')
    state = TaskState(TaskResult('run', 'session', 'task_only', artifact_dir=str(tmp_path / 'run')),
                      RunLimits())
    calls = []
    results = iter([
        {'status': 6, 'arrived': False, 'start_pose': [0., 0., 0.], 'pose': [.2, 0., 0.]},
        {'status': 'no_new_route_evidence', 'arrived': False},
        {'status': 'no_path', 'arrived': False},
        {'status': 4, 'arrived': True},
        {'status': 4, 'arrived': True},
        {'status': 4, 'arrived': True},
    ])

    async def ros(script, command, payload):
        calls.append(payload)
        return next(results)

    async def observe(direction):
        return ToolResult(content='{}')

    async def no_velocity():
        pass

    monkeypatch.setattr(navigation, 'run_ros_json', ros)
    monkeypatch.setattr(navigation, 'stop_velocity', no_velocity)
    monkeypatch.setattr(observation, 'get_observation', observe)

    async def exercise():
        token = CURRENT_TASK.set(state)
        try:
            for x in (1., 1., 1., 2., 1., 1.):
                await state.tool_hook('navigate_to', navigation.navigate_to, {'x': x, 'y': 0.})
        finally:
            CURRENT_TASK.reset(token)

    asyncio.run(exercise())
    assert [p.get('verify_path', False) for p in calls] == [False, True, True, False, True, False]
    assert calls[1]['failed_poses'] == [[0., 0., 0.], [.2, 0., 0.]]
    assert calls[2]['failed_poses'] == calls[1]['failed_poses']
    assert 'failed_poses' not in calls[4]  # Let the planner detect that a route has reopened.


def test_short_step_only_when_it_can_reach_the_requested_range():
    import math

    from agent.tools.approach_target import _forward_distance_to_range

    bounds = [[0., 0., 0.], [1., 1., 2.]]
    assert _forward_distance_to_range([-.83, .5, 0.], bounds, .75) == .15
    assert .2 <= _forward_distance_to_range([-.92, .5, 0.], bounds, .75) <= .23
    assert _forward_distance_to_range([-.83, .5, math.pi], bounds, .75) is None
    assert _forward_distance_to_range([-.6, .5, 0.], bounds, .75) is None
    assert _forward_distance_to_range([-1.5, .5, 0.], bounds, .75) is None


def test_alternative_waypoint_cannot_complete_original_goal(tmp_path):
    from agent.finish_confirmation import requested_waypoint
    from agent.task_state import TaskResult, TaskState
    from evaluation.contracts import RunLimits

    state = TaskState(TaskResult('run', 'session', 'task_only', artifact_dir=str(tmp_path / 'run')),
                      RunLimits())
    state.completion_waypoint = requested_waypoint('前往坐标 (-7.35, -4.0)。受阻时尝试备选点。')
    stop_result = dict(status='stopped', motion_enabled=False, pose=[-8.4, -4.3, 0.])

    async def exercise():
        rejection = await state.record_finish(stop_result, 'completed', None, None, 'Reached the alternative.')
        assert rejection['finish_rejected'] == 'original_waypoint_not_reached'
        assert rejection['requested_waypoint'] == [-7.35, -4.]
        assert state.finish is None
        assert await state.record_finish(stop_result, 'incomplete', None, None, 'Original waypoint blocked.') is None
        assert state.finish['outcome'] == 'incomplete'

    asyncio.run(exercise())


@pytest.mark.parametrize(('distance', 'verdict', 'rejection'), [
    (None, None, 'missing_target_distance'),
    (.81, None, 'target_distance_exceeded'),
    (.57, 'uncertain', 'visual_target_unconfirmed'),
    (.62, 'confirmed', None),
])
def test_range_finish_requires_current_target_evidence(monkeypatch, tmp_path, distance, verdict, rejection):
    from agent import runner

    jpeg = b64encode(next(SNAPSHOT.rglob('rgb.jpg')).read_bytes()).decode()
    pose = [1., 2., 0.]
    frame = dict(image_id='frame-current', observation_id=42, pose=pose,
                 capture_session_id='session', episode=1, direction='front')
    attempt = dict(finish=True, outcome='completed', report='Marker identified.', image_id=frame['image_id'])
    fallback = dict(finish=True, outcome='incomplete', report='Insufficient target evidence.')
    calls = [('pose_projection', {'image_id': frame['image_id'], 'bbox': [100, 100, 800, 800]})] if distance is not None else []
    calls.append(('stop', attempt))
    if verdict == 'uncertain':
        calls.append(('stop', attempt))  # Same evidence must reuse one review.
    if rejection:
        calls.append(('stop', fallback))
    nav_requests, review_requests, park_calls = [], [], []

    def respond(request):
        body = json.loads(request.content)
        if body.get('response_format'):
            review_requests.append(body)
            assert 'tools' not in body and '<room_memory>' not in json.dumps(body)
            user_message = body['messages'][1]['content']
            assert user_message[0]['text'] == task
            assert len(user_message) == 3
            message = dict(role='assistant',
                           content=json.dumps(dict(verdict=verdict, evidence='Classification of the cropped view.')))
            finish = 'stop'
        else:
            index = len(nav_requests)
            nav_requests.append(body)
            name, args = calls[index]
            tool = dict(id=f'call-{index}', type='function',
                        function=dict(name=name, arguments=json.dumps(args)))
            message = dict(role='assistant', content=None, tool_calls=[tool])
            finish = 'tool_calls'
        return httpx.Response(200, json=dict(
            id='fixture', object='chat.completion', created=0, model='qwen3.6-35b-a3b',
            choices=[dict(index=0, finish_reason=finish, message=message)],
            usage=dict(prompt_tokens=100, completion_tokens=10, total_tokens=110)))

    class ReplayTransport(runner.AuditTransport):
        def __init__(self, state):
            super().__init__(state, transport=httpx.MockTransport(respond))

    async def ros(script, command, payload):
        if script.endswith('get_observation.py'):
            return dict(frame, image=jpeg)
        if script.endswith('pose_projection.py'):
            return dict(image_id=frame['image_id'], distance_m=distance, bbox=payload['bbox'],
                        images=[jpeg, jpeg], crop={'roi_pixels': [0, 0, 2, 2]})
        assert script.endswith('stop.py') and payload is False
        park_calls.append(payload)
        return dict(status='stopped', motion_enabled=False, observation_id=43,
                    pose=pose, episode=1, capture_session_id='session')

    async def no_velocity():
        pass

    monkeypatch.setattr(runner, 'AuditTransport', ReplayTransport)
    monkeypatch.setenv('QWEN_MODEL', 'qwen3.6-35b-a3b')
    monkeypatch.setenv('QWEN_BASE_URL', 'http://model.invalid/v1')
    monkeypatch.setenv('QWEN_API_KEY', 'local-replay-key')
    monkeypatch.delenv('ROOM_MEMORY_PHASE2_PROFILE', raising=False)
    for name in ('get_observation', 'pose_projection', 'stop'):
        monkeypatch.setattr(import_module(f'agent.tools.{name}'), 'run_ros_json', ros)
    monkeypatch.setattr(import_module('agent.tools.get_observation'), 'stop_velocity', no_velocity)
    monkeypatch.setattr(import_module('agent.tools.stop'), 'pause_velocity', no_velocity)

    task = 'Find the marker and stop within 75 cm of its horizontal boundary.'
    result = asyncio.run(runner.astart_task(task, policy='task_only', snapshot_path=SNAPSHOT, artifact_dir=tmp_path))
    assert result.status == ('completed' if rejection is None else 'incomplete')
    assert result.termination_reason == 'explicit_finish' and result.cleanup_stop['status'] == 'stopped'
    assert len(nav_requests) == len(calls)
    assert len(review_requests) == (verdict is not None)
    assert result.usage_complete and result.model_requests == len(nav_requests) + len(review_requests)
    assert len(park_calls) == sum(name == 'stop' for name, _ in calls) + 1
    if rejection is None:
        assert result.completion_evidence['source'] == 'projected_surface'
        assert result.completion_evidence['requested_distance_m'] == .75
        assert result.completion_evidence['visual_review']['verdict'] == 'confirmed'
    else:
        feedback = [m['content'] for m in nav_requests[-1]['messages'] if m['role'] == 'tool']
        assert any(rejection in item for item in feedback)
        records = (Path(result.artifact_dir) / 'tools').glob('*.json')
        rejected = [row['result'] for path in records if (row := json.loads(path.read_text()))['tool_name'] == 'stop'
                    and row['result'].get('finish_rejected') == rejection]
        assert rejected and all(item['status'] == 'stopped' for item in rejected)

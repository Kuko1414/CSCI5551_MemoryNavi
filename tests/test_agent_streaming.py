"""Exercise Agno streaming through the task and HTTP audit entrypoints."""

import asyncio
from base64 import b64encode
from importlib import import_module
import json
from pathlib import Path

import httpx
import pytest

from agent import runner
from agent.task_state import CURRENT_TASK

SNAPSHOT = Path(__file__).parent / 'fixtures' / 'spatial_memory_v2'
USAGE = {'prompt_tokens': 8, 'completion_tokens': 4, 'total_tokens': 12}


def chunk(delta=None, *, finish=None, usage=None):
    choices = [] if delta is None else [dict(index=0, delta=delta, finish_reason=finish)]
    return dict(id='test', object='chat.completion.chunk', created=0, model='qwen3.6-35b-a3b',
                choices=choices, usage=usage)


def frame(data):
    value = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f'data: {value}\r\n\r\n'.encode()


class SSE(httpx.AsyncByteStream):
    def __init__(self, frames, *, wait_after_first=None):
        self.frames = frames
        self.wait_after_first = wait_after_first
        self.closed = 0

    async def __aiter__(self):
        for index, data in enumerate(self.frames):
            encoded = frame(data)
            for offset in range(0, len(encoded), 13):
                yield encoded[offset:offset + 13]
            if index == 0 and self.wait_after_first:
                await self.wait_after_first.wait()

    async def aclose(self):
        self.closed += 1


def replay(monkeypatch, respond):
    class ReplayTransport(runner.AuditTransport):
        def __init__(self, state):
            super().__init__(state, transport=httpx.MockTransport(respond))

    async def stop_ros(*_):
        return dict(status='stopped', motion_enabled=False)

    async def camera_ros(script, direction):
        return dict(image=b64encode(next(SNAPSHOT.rglob('rgb.jpg')).read_bytes()).decode(),
                    direction=direction, image_id='front-1', observation_id=1, pose=[0., 0., 0.],
                    capture_session_id='session', episode=1)

    monkeypatch.setattr(runner, 'AuditTransport', ReplayTransport)
    monkeypatch.setattr(import_module('agent.tools.get_observation'), 'run_ros_json', camera_ros)
    monkeypatch.setattr(import_module('agent.tools.stop'), 'run_ros_json', stop_ros)
    monkeypatch.setenv('QWEN_MODEL', 'qwen3.6-35b-a3b')
    monkeypatch.setenv('QWEN_BASE_URL', 'http://model.invalid/v1')
    monkeypatch.setenv('QWEN_API_KEY', 'test-stream-key')
    monkeypatch.setenv('AGNO_TELEMETRY', 'false')


@pytest.mark.parametrize('invalid_content', [None, '', '<tool_code>fake_tool()</tool_code>'])
def test_text_arrives_during_request_and_streamed_tools_finish(monkeypatch, tmp_path, invalid_content):
    async def run():
        visible = asyncio.Event()
        updates = []
        requests = []
        streams = []
        audit_events = []
        moved = 0

        async def move() -> str:
            """Simulate one measured motion phase."""
            nonlocal moved
            moved += 1
            state = CURRENT_TASK.get()
            state.event(dict(event='phase_start', phase='motion', operation_id='move'))
            state.event(dict(event='phase_end', operation_id='move', execution_seconds=0))
            return 'waypoint reached'

        def progress(update):
            updates.append(update)
            if update.get('content') == '出发':
                visible.set()

        def respond(request):
            body = json.loads(request.content)
            assert body['stream'] is True and body['stream_options']['include_usage'] is True
            assert body['max_completion_tokens'] == 32768
            assert body['chat_template_kwargs']['enable_thinking'] is False
            requests.append(body)
            index = len(requests) - 1
            if invalid_content is not None and index == 0:
                chunks = [chunk({'content': invalid_content[:6]}), chunk({'content': invalid_content[6:]}),
                          chunk({}, finish='stop')]
                wait = None
            else:
                name = 'move' if moved == 0 else 'stop'
                arguments = '{}' if name == 'move' else '{"finish":true,"report":"Fixture complete"}'
                delta = dict(index=0, id=f'call-{index}', type='function',
                             function=dict(name=name, arguments=arguments[:10]))
                remaining = dict(index=0, function=dict(arguments=arguments[10:]))
                chunks = [chunk({'tool_calls': [delta]}), chunk({'tool_calls': [remaining]}),
                          chunk({}, finish='tool_calls')]
                wait = None
                if name == 'move':
                    chunks[:0] = [chunk({'content': '出发'}), chunk({'reasoning_content': 'hidden reasoning'})]
                    wait = visible
            stream = SSE([*chunks, chunk(usage=USAGE), '[DONE]'], wait_after_first=wait)
            streams.append(stream)
            return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=stream)

        replay(monkeypatch, respond)
        from agent.tools.stop import stop_function
        result = await asyncio.wait_for(runner.astart_task(
            'Move once and park.', snapshot_path=SNAPSHOT, artifact_dir=tmp_path,
            tools=[move, stop_function()], stream_event_sink=progress, event_sink=audit_events.append,
        ), timeout=8)
        assert result.status == 'incomplete' and result.termination_reason == 'explicit_finish'
        assert result.report == 'Fixture complete' and result.cleanup_stop['status'] == 'stopped'
        expected = 2 + (invalid_content is not None)
        assert result.model_requests == expected and result.usage == [USAGE] * expected
        assert result.usage_complete and moved == 1
        assert [u['tool_name'] for u in updates if u['event'] == 'ToolCallStarted'] == ['move', 'stop']
        assert [u['tool_name'] for u in updates if u['event'] == 'ToolCallCompleted'] == ['move', 'stop']
        assert 'hidden reasoning' not in str(updates)
        assert 'Fixture complete' not in str(updates)
        assert all(stream.closed == 1 for stream in streams)
        assert len([e for e in audit_events if e['event'] == 'model_request_completed']) == expected
        assert audit_events[-1]['event'] == 'agent_terminal'
        archive = Path(result.artifact_dir)
        responses = [json.loads(p.read_text()) for p in (archive / 'responses').glob('*.json')]
        assert len(responses) == expected and all(r['done'] and r['usage'] == USAGE for r in responses)
        if invalid_content is not None:
            assert len([e for e in audit_events if e['event'] == 'tool_format_repair']) == 1
            assert 'previous response did not execute a tool' in requests[1]['messages'][0]['content']

    asyncio.run(run())


def test_cancelling_stream_closes_response_and_persists_task(monkeypatch, tmp_path):
    async def run():
        visible = asyncio.Event()
        blocked = asyncio.Event()
        response = SSE([chunk({'content': 'partial'})], wait_after_first=blocked)

        def progress(update):
            if update.get('content') == 'partial':
                visible.set()

        replay(monkeypatch, lambda _: httpx.Response(
            200, headers={'content-type': 'text/event-stream'}, stream=response))
        task = asyncio.create_task(runner.astart_task(
            'Wait for response.', snapshot_path=SNAPSHOT, artifact_dir=tmp_path,
            tools=[], stream_event_sink=progress,
        ))
        await asyncio.wait_for(visible.wait(), timeout=5)
        task.cancel()
        result = await task
        assert result.status == 'cancelled' and result.termination_reason == 'external_cancellation'
        assert result.model_requests == 1 and not result.usage_complete
        assert result.cleanup_stop['status'] == 'stopped' and response.closed == 1
        archive = Path(result.artifact_dir)
        assert json.loads((archive / 'result.json').read_text())['status'] == 'cancelled'
        events = [json.loads(line) for line in (archive / 'events.jsonl').read_text().splitlines()]
        model = next(e['operation_id'] for e in events if e.get('phase') == 'model')
        assert sum(e['event'] == 'phase_end' and e['operation_id'] == model for e in events) == 1
        assert sum(e['event'] == 'model_request_failed' for e in events) == 1

    asyncio.run(run())

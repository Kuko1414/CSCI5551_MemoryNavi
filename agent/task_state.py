"""Per-task lifecycle, audit files and the native Agno request boundary."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import time

import httpx

from evaluation.contracts import RunLimits
from evaluation.runner import BudgetExceeded, BudgetMeter
from .context_window import ContextWindow


CURRENT_TASK: ContextVar[TaskState | None] = ContextVar('memorynavi_task', default=None)


class TaskAbort(BaseException):
    """Escape SDK exception-to-tool-result conversion at the lifecycle boundary."""
    def __init__(self, cause: Exception):
        self.cause = cause


@dataclass
class TaskResult:
    run_id: str
    session_id: str
    policy: str
    snapshot_id: str | None = None
    snapshot_path: str | None = None
    status: str = 'failed'
    termination_reason: str = 'not_started'
    requested_finish: bool = False
    report: str = ''
    confirmation_image_id: str | None = None
    confirmation_observation_id: int | None = None
    stop_observation_id: int | None = None
    capture_session_id: str | None = None
    episode: int | None = None
    last_motion_end_sim_time: float | None = None
    model_requests: int = 0
    usage: list = field(default_factory=list)
    usage_complete: bool = False
    timings: dict = field(default_factory=dict)
    artifact_dir: str = ''
    cleanup_stop: dict | None = None
    # Independent navigation acceptance is owned by evaluation, not the model.
    acceptance: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class TaskState:
    def __init__(self, result: TaskResult, limits: RunLimits, event_sink=None):
        self.result = result
        self.root = Path(result.artifact_dir)
        self.root.mkdir(parents=True, exist_ok=False)
        self.meter = BudgetMeter(limits)
        self.sink = event_sink
        self.sequence = 0
        self.snapshot = None
        self.memory_view = None
        self.navigation_goal = None
        self.last_navigation_failure = None
        self.context = ContextWindow(result.run_id)
        self.frames: dict[str, dict] = {}
        self.sent_images: set[str] = set()
        self.finish = None
        self.processes = set()
        self.remote_token = os.urandom(16).hex()
        self.motion_generation = 0
        self.frozen = False
        self.phase_starts = {}
        self.phase_seconds = {}
        self.tool_seconds = {}
        self.secrets = [v for k, v in os.environ.items() if len(v) >= 8 and
                        any(word in k.upper() for word in ('KEY', 'TOKEN', 'PASSWORD', 'SECRET'))]

    def clean(self, value):
        if isinstance(value, dict):
            return {k: ('[REDACTED]' if any(w in k.lower() for w in
                    ('api_key', 'authorization', 'password', 'access_token')) else self.clean(v))
                    for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.clean(v) for v in value]
        if isinstance(value, str):
            for secret in self.secrets:
                value = value.replace(secret, '[REDACTED]')
        return value

    def save(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.clean(value), ensure_ascii=False, indent=2,
                                   allow_nan=False, default=str) + '\n', encoding='utf-8')
        return name

    def event(self, event, *, checked=True):
        event = self.clean(dict(event))
        try:
            if checked and not self.frozen:
                self.meter.event(event)
                if self.sink is not None:
                    self.sink(event)
        except Exception as exc:
            raise TaskAbort(exc) from exc
        now = time.monotonic()
        if event['event'] == 'phase_start':
            self.phase_starts[event['operation_id']] = (event['phase'], now)
        elif event['event'] == 'phase_end':
            entry = self.phase_starts.pop(event['operation_id'], None)
            if entry is not None:
                phase, start = entry
                duration = event.get('execution_seconds', 0.) if phase in ('motion', 'settling') else now-start
                self.phase_seconds[phase] = self.phase_seconds.get(phase, 0.) + duration
        event['elapsed_wall_seconds'] = time.monotonic() - self.meter.start
        with (self.root / 'events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n')

    def next_id(self, prefix):
        self.sequence += 1
        return f'{prefix}{self.sequence:04d}'

    def audit_memory(self, action, *, payload=None, details=None, request_id=None):
        from spatial_memory.memory import record_ids, serialize
        payload = payload if payload is not None else self.memory_view.payload()
        name = request_id or self.next_id('memory')
        encoded = serialize(payload).encode('utf-8')
        folder = self.root / 'memory'
        folder.mkdir(exist_ok=True)
        (folder / (name + '.json')).write_bytes(encoded)
        audit = dict(action=action, policy=payload['policy'], snapshot_id=payload['snapshot_id'],
                     memory_view_id=payload['memory_view_id'], selected_room_ids=payload['selected_room_ids'],
                     record_ids=record_ids(payload), json_bytes=len(encoded), **(details or {}))
        path = self.save(f'memory/{name}.audit.json', audit)
        self.event(dict(event='memory_' + action, request_id=request_id, result_path=path))
        return encoded.decode('utf-8'), audit

    def assemble_memory(self, body, request_id):
        if self.memory_view is None:
            return body
        from spatial_memory.memory import record_ids, serialize
        operation = self.next_id('context')
        self.event(dict(event='phase_start', phase='context_assembly', operation_id=operation))
        try:
            payload = self.memory_view.payload()
            ids = {kind: set(values) for kind, values in record_ids(payload).items()}
            history_bytes = 0
            for message in body['messages']:
                if message.get('role') != 'tool' or not isinstance(message.get('content'), str):
                    continue
                text = message['content']
                try:
                    value = json.loads(text)
                except ValueError:
                    continue
                if isinstance(value, dict) and 'semantic_record_ids' in value:
                    history_bytes += len(text.encode('utf-8'))
                    for kind, values in value['semantic_record_ids'].items():
                        ids[kind].update(values)
            text, _ = self.audit_memory('request', payload=payload, request_id=request_id,
                details=dict(history_json_bytes=history_bytes,
                             total_json_bytes=len(serialize(payload).encode('utf-8'))+history_bytes,
                             context_record_ids={k:sorted(v) for k,v in ids.items()}))
            message = dict(role='system', content='<room_memory>\n' + text + '\n</room_memory>')
            # HTTP-only insertion leaves Agno's own history free of repeated
            # memory blocks. Each serialized request gets exactly one view.
            index = next((i for i,m in enumerate(body['messages']) if m['role'] not in ('system','developer')), len(body['messages']))
            body['messages'].insert(index, message)
            return body
        finally:
            self.event(dict(event='phase_end', operation_id=operation))

    def register_images(self, result, tool_name):
        content = result.content if hasattr(result, 'content') else result
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except (TypeError, ValueError):
                return
        if not isinstance(content, dict):
            return
        if tool_name == 'get_observation' and getattr(result, 'images', None):
            content['run_id'] = self.result.run_id
            for frame in content.get('frames', [content]):
                frame['run_id'] = self.result.run_id
                frame['timestamp'] = frame.get('stamp')
            result.content = json.dumps(content, ensure_ascii=False)
        frames = content.get('frames', [content])
        images = getattr(result, 'images', None) or []
        self.context.register(tool_name, content, images)
        for i, image in enumerate(images):
            data = image.content
            if data is None:
                continue
            frame = frames[min(i, len(frames)-1)]
            image_id = frame.get('image_id')
            digest = hashlib.sha256(data).hexdigest()
            (self.root / 'images').mkdir(exist_ok=True)
            (self.root / 'images' / (digest + '.jpg')).write_bytes(data)
            if image_id:
                if tool_name == 'get_observation':
                    generation = -1 if content.get('direction') == 'doorway' else self.motion_generation
                    self.frames[image_id] = {**frame, 'motion_generation': generation}
                    self.result.episode = frame.get('episode')
                    self.result.capture_session_id = frame.get('capture_session_id')
                    if self.result.last_motion_end_sim_time is None and self.motion_generation == 0:
                        self.result.last_motion_end_sim_time = 0.

    async def tool_hook(self, name, function, arguments):
        start = time.monotonic()
        operation = self.next_id('tool')
        self.event(dict(event='tool_started', operation_id=operation, tool_name=name, arguments=arguments))
        retrieval = name == 'query_room_memory'
        if retrieval:
            self.event(dict(event='phase_start', phase='retrieval', operation_id=operation))
        if name == 'navigate_to' and arguments.get('x') is not None and arguments.get('y') is not None:
            self.navigation_goal = [arguments['x'],arguments['y']]
        try:
            value = await function(**arguments)
            self.register_images(value, name)
            content = value.content if hasattr(value, 'content') else value
            if name == 'navigate_to' and isinstance(content,dict):
                if content.get('arrived') is False:
                    self.last_navigation_failure = dict(arguments=arguments,result=content)
                elif content.get('arrived') is True and arguments.get('x') is not None and arguments.get('y') is not None:
                    self.navigation_goal = None
                    self.last_navigation_failure = None
            if self.memory_view is not None and name in ('get_observation', 'navigate_to', 'stop'):
                observation = json.loads(content) if isinstance(content, str) else content
                if isinstance(observation, dict) and observation.get('pose') is not None:
                    before = self.memory_view.payload()['memory_view_id']
                    self.memory_view.update_pose(observation['pose'])
                    if self.memory_view.payload()['memory_view_id'] != before:
                        self.audit_memory('pose_update')
            path = self.save(f'tools/{operation}.json', dict(tool_name=name, arguments=arguments, result=content))
            self.event(dict(event='tool_completed', operation_id=operation, tool_name=name, result_path=path))
            if name == 'query_room_memory' and isinstance(value, dict):
                from agno.tools.function import ToolResult
                return ToolResult(content=json.dumps(value, ensure_ascii=False, allow_nan=False))
            return value
        except BaseException as exc:
            if name == 'navigate_to' and isinstance(exc,Exception):
                self.last_navigation_failure = dict(arguments=arguments,error=type(exc).__name__)
            self.event(dict(event='tool_failed', operation_id=operation, tool_name=name,
                            error=type(exc).__name__), checked=False)
            raise
        finally:
            self.tool_seconds[name] = self.tool_seconds.get(name, 0.) + time.monotonic()-start
            if retrieval:
                self.event(dict(event='phase_end', operation_id=operation))

    def record_finish(self, result, outcome, observation_id, image_id, report):
        frame = self.frames.get(image_id)
        if image_id is None and observation_id is not None:
            matches = [(iid, f) for iid, f in self.frames.items()
                       if f.get('observation_id') == observation_id and iid in self.sent_images]
            if len(matches) == 1:
                image_id, frame = matches[0]
        valid = (frame is not None and image_id in self.sent_images and
                 frame['motion_generation'] == self.motion_generation and
                 frame.get('episode') == result.get('episode') and
                 frame.get('capture_session_id') == result.get('capture_session_id') and
                 (observation_id is None or frame.get('observation_id') == observation_id))
        self.finish = dict(outcome=outcome, valid_confirmation=valid,
                           confirmation_image_id=image_id if valid else None,
                           confirmation_observation_id=frame.get('observation_id') if valid else observation_id,
                           capture_session_id=frame.get('capture_session_id') if valid else result.get('capture_session_id'),
                           episode=frame.get('episode') if valid else result.get('episode'),
                           stop_observation_id=result.get('observation_id'), report=report,
                           stopped=result.get('status') == 'stopped' and result.get('motion_enabled') is False)

    def close_phases(self):
        # An interrupted interval has no completed execution measurement. Count
        # it as online, rather than silently deducting a partial subprocess.
        for operation in list(self.meter.active):
            self.event(dict(event='phase_end', operation_id=operation, execution_seconds=0.), checked=False)
            self.meter.active.pop(operation, None)


class AuditTransport(httpx.AsyncBaseTransport):
    """Record actual JSON bodies at the HTTP boundary; never persist headers."""
    def __init__(self, state: TaskState, transport=None):
        self.state = state
        self.inner = transport or httpx.AsyncHTTPTransport()
        self.format_repaired = False

    async def handle_async_request(self, request):
        response = await self._send(request)
        if self.format_repaired or not response.is_success:
            return response
        choices = response.json().get('choices') or []
        if choices:
            message = choices[0].get('message', {})
            if '<tool_code>' in (message.get('content') or '') and not message.get('tool_calls'):
                self.format_repaired = True
                self.state.event(dict(event='tool_format_repair'))
                await response.aclose()
                return await self._send(request, repair=True)
        return response

    async def _send(self, request, repair=False):
        state = self.state
        body = json.loads(await request.aread())
        request_id = state.next_id('request')
        operation = state.next_id('context')
        state.event(dict(event='phase_start', phase='context_window', operation_id=operation))
        try:
            body, context_audit = state.context.assemble(body,
                requests_completed=state.meter.requests, motion_generation=state.motion_generation)
            state.save(f'context/{request_id}.json', context_audit)
        finally:
            state.event(dict(event='phase_end', operation_id=operation))
        body = state.assemble_memory(body, request_id)
        # Qwen's native chat template accepts only one leading system message.
        # Keep every instruction/progress/memory block, in its original order.
        messages = body['messages']
        leading = 0
        while leading < len(messages) and messages[leading]['role'] == 'system':
            leading += 1
        if leading > 1:
            body['messages'] = [dict(role='system', content='\n\n'.join(
                message['content'] for message in messages[:leading]))] + messages[leading:]
        if repair:
            body['messages'][0]['content'] += (
                '\nYour last response used <tool_code> text. That action did not execute. '
                'Use a native tool call now, or call stop to finish the task.')
        encoded = json.dumps(body, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
        headers = {k:v for k,v in request.headers.items() if k.lower() != 'content-length'}
        request = httpx.Request(request.method, request.url, headers=headers,
                                content=encoded, extensions=request.extensions)
        image_ids = [r['image_id'] for r in context_audit['images']]
        path = f'requests/{request_id}.json'
        state.event(dict(event='model_request_started', request_id=request_id,
                         request_path=path, image_ids=image_ids))
        state.save(path, body)
        state.sent_images.update(image_ids)
        operation = state.next_id('api')
        state.event(dict(event='phase_start', phase='model', operation_id=operation))
        response = None
        try:
            response = await self.inner.handle_async_request(request)
            raw = await response.aread()
            try:
                payload = json.loads(raw)
            except ValueError:
                payload = {'invalid_json': raw.decode('utf-8', errors='replace')}
            response_path = state.save(f'responses/{request_id}.json', payload)
            usage = payload.get('usage')
            state.result.usage.append(usage)
            state.event(dict(event='model_request_completed', request_id=request_id,
                             response_path=response_path, usage=usage, status=response.status_code))
            # aread() has decoded gzip/deflate. The rebuilt response contains
            # decoded bytes and must not advertise the old encoding/length.
            headers = {k: v for k, v in response.headers.items()
                       if k.lower() not in ('content-encoding', 'content-length')}
            return httpx.Response(response.status_code, headers=headers, content=raw, request=request)
        except BaseException as exc:
            state.event(dict(event='model_request_failed', request_id=request_id,
                             error=type(exc).__name__), checked=False)
            raise
        finally:
            if response is not None:
                await response.aclose()
            state.event(dict(event='phase_end', operation_id=operation))

    async def aclose(self):
        await self.inner.aclose()

"""Per-task lifecycle, audit files and the native Agno request boundary."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import time

import httpx

from evaluation.contracts import RunLimits
from evaluation.runner import BudgetMeter
from .context_window import ContextWindow
from .tools.motion_geometry import XY_TOLERANCE_M


CURRENT_TASK: ContextVar[TaskState | None] = ContextVar('memorynavi_task', default=None)
FINISH_REVIEW: ContextVar[list[dict] | None] = ContextVar('memorynavi_finish_review', default=None)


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
    completion_evidence: dict | None = None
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
        self.completion_distance_m = None
        self.completion_waypoint = None
        self.approach_measurement = None
        self.verify_target = None
        self.visual_reviews = {}
        self.processes = set()
        self.remote_token = os.urandom(16).hex()
        self.motion_generation = 0
        self.photo_step_used = False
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
        return content

    async def tool_hook(self, name, function, arguments):
        start = time.monotonic()
        operation = self.next_id('tool')
        self.event(dict(event='tool_started', operation_id=operation, tool_name=name, arguments=arguments))
        retrieval = name == 'query_room_memory'
        if retrieval:
            self.event(dict(event='phase_start', phase='retrieval', operation_id=operation))
        waypoint = (name == 'navigate_to' and arguments.get('x') is not None and
                    arguments.get('y') is not None and arguments.get('direction') is None and
                    not arguments.get('reverse'))
        if waypoint:
            self.navigation_goal = [arguments['x'], arguments['y']]
        elif name == 'approach_target':
            self.navigation_goal = None
        try:
            value = await function(**arguments)
            observation = self.register_images(value, name)
            content = value.content if hasattr(value, 'content') else value
            if name == 'approach_target' and arguments.get('object_id') and observation is not None:
                distance = observation.get('distance_to_memory_boundary_m')
                if isinstance(distance, (int, float)) and math.isfinite(distance) and distance >= 0:
                    self.approach_measurement = dict(image_id=observation.get('image_id'),
                        source='memory_boundary', object_id=arguments['object_id'], distance_m=distance)
            if name in ('navigate_to', 'approach_target') and observation is not None:
                if observation.get('arrived') is not True:
                    self.last_navigation_failure = dict(tool=name, arguments=arguments, result=observation)
                    if observation.get('status') == 'object_center':
                        self.navigation_goal = None
                    elif name == 'approach_target' and observation.get('goal_pose') is not None:
                        self.navigation_goal = observation['goal_pose'][:2]
                elif waypoint or name == 'approach_target':
                    self.navigation_goal = None
                    self.last_navigation_failure = None
            if (self.memory_view is not None and name in ('get_observation', 'navigate_to', 'stop') and
                    observation is not None and observation.get('pose') is not None):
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
            if name in ('navigate_to', 'approach_target') and isinstance(exc, Exception):
                self.last_navigation_failure = dict(tool=name, arguments=arguments, error=type(exc).__name__)
            self.event(dict(event='tool_failed', operation_id=operation, tool_name=name,
                            error=type(exc).__name__), checked=False)
            raise
        finally:
            self.tool_seconds[name] = self.tool_seconds.get(name, 0.) + time.monotonic()-start
            if retrieval:
                self.event(dict(event='phase_end', operation_id=operation))

    async def _check_completion_evidence(self, image_id):
        source = next(slot for slot in self.context.observations if slot['metadata']['image_id'] == image_id)
        measurement = self.approach_measurement
        slots = [source]
        if measurement is not None and measurement['image_id'] == image_id:
            candidate = self.memory_view.payload().get('named_object_candidate') if self.memory_view else None
            if candidate is None or candidate['id'] != measurement['object_id']:
                measurement = None
        else:
            measurement = None
        if measurement is None:
            projection_slots = [slot for slot in self.context.projection if slot['metadata']['image_id'] == image_id]
            if projection_slots:
                projection = projection_slots[-1]['metadata']['projection']
                distance = projection.get('distance_m')
                if isinstance(distance, (float, int)) and math.isfinite(distance) and distance >= 0:
                    measurement = dict(image_id=image_id, source='projected_surface', distance_m=distance,
                                       bbox=projection.get('bbox'))
                    slots = projection_slots
        if measurement is None or measurement['image_id'] != image_id:
            return None, dict(finish_rejected='missing_target_distance',
                              reason='Measure the target on this image with pose_projection.')
        evidence = dict(measurement, requested_distance_m=self.completion_distance_m)
        if measurement['distance_m'] > self.completion_distance_m:
            return evidence, dict(finish_rejected='target_distance_exceeded',
                                  reason='The measured distance exceeds the distance in the task.')
        key = image_id, tuple(slot['sha256'] for slot in slots)
        review = self.visual_reviews.get(key)
        if review is None:
            if self.meter.requests >= self.meter.limits.max_requests:
                return evidence, dict(finish_rejected='visual_review_unavailable',
                                      reason='No model request remains for visual confirmation.')
            review = await self.verify_target(slots)
            if review['verdict'] == 'unavailable':
                return evidence, dict(finish_rejected='visual_review_unavailable', reason=review['evidence'])
            self.visual_reviews[key] = review
        evidence['visual_review'] = review
        if review['verdict'] != 'confirmed':
            return evidence, dict(finish_rejected='visual_target_unconfirmed',
                                  reason=review['evidence'])
        return evidence, None

    async def record_finish(self, result, outcome, observation_id, image_id, report):
        if outcome == 'completed' and self.completion_waypoint is not None:
            pose = result.get('pose')
            if pose is None or math.dist(pose[:2], self.completion_waypoint) > XY_TOLERANCE_M:
                return dict(finish_rejected='original_waypoint_not_reached',
                            requested_waypoint=self.completion_waypoint,
                            reason='The original requested waypoint was not reached. If it remains blocked and '
                                   'the alternative was already attempted, finish incomplete and report both outcomes.')
        frame = self.frames.get(image_id)
        if image_id is None and observation_id is not None:
            matches = [(iid, f) for iid, f in self.frames.items()
                       if f.get('observation_id') == observation_id and iid in self.sent_images]
            if len(matches) == 1:
                image_id, frame = matches[0]
        valid = (frame is not None and image_id in self.sent_images and
                 any(slot['metadata']['image_id'] == image_id for slot in self.context.observations) and
                 frame['motion_generation'] == self.motion_generation and
                 frame.get('episode') == result.get('episode') and
                 frame.get('capture_session_id') == result.get('capture_session_id') and
                 (observation_id is None or frame.get('observation_id') == observation_id))
        if outcome == 'completed' and not valid:
            return dict(finish_rejected='invalid_confirmation',
                        reason='Use a current image already seen after the last movement, or finish incomplete.')
        evidence = None
        if outcome == 'completed' and self.completion_distance_m is not None:
            evidence, rejection = await self._check_completion_evidence(image_id)
            if rejection:
                return {**rejection, 'completion_evidence': evidence}
        self.finish = dict(outcome=outcome,
                           confirmation_image_id=image_id if valid else None,
                           confirmation_observation_id=frame.get('observation_id') if valid else observation_id,
                           capture_session_id=frame.get('capture_session_id') if valid else result.get('capture_session_id'),
                           episode=frame.get('episode') if valid else result.get('episode'),
                           completion_evidence=evidence,
                           stop_observation_id=result.get('observation_id'), report=report,
                           stopped=result.get('status') == 'stopped' and result.get('motion_enabled') is False)
        return None

    def close_phases(self):
        # An interrupted interval has no completed execution measurement. Count
        # it as online, rather than silently deducting a partial subprocess.
        for operation in list(self.meter.active):
            self.event(dict(event='phase_end', operation_id=operation, execution_seconds=0.), checked=False)
            self.meter.active.pop(operation, None)


def _format_repair_reason(content, tool_calls, finish_reason):
    if tool_calls:
        return None
    if '<tool_code>' in content:
        return 'pseudo_tool_code'
    if finish_reason == 'stop':
        return 'missing_native_tool_call' if content.strip() else 'empty_response'
    return None


async def _sse_frames(response):
    lines = []
    async for line in response.aiter_lines():
        if line:
            lines.append(line)
        elif lines:
            data = '\n'.join(field[5:].removeprefix(' ') for field in lines if field.startswith('data:'))
            yield ('\n'.join(lines) + '\n\n').encode('utf-8'), data
            lines.clear()


class AuditedModelStream(httpx.AsyncByteStream):
    """Forward SSE frames and complete the model phase before handing off to tools."""

    def __init__(self, transport, request_id, operation, response, repair):
        self.transport = transport
        self.request_id = request_id
        self.operation = operation
        self.response = response
        self.repair = repair
        self.chunks = []
        self.usage = None
        self.finish_reason = None
        self.done = False
        self.closed = False

    async def __aiter__(self):
        content = []
        tool_calls = False
        done_frame = b''
        try:
            async for frame, data in _sse_frames(self.response):
                if data == '[DONE]':
                    self.done = True
                    done_frame = frame
                    break
                if data:
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        self.chunks.append({'invalid_json': data})
                        raise
                    self.chunks.append(chunk)
                    if chunk.get('error'):
                        raise ValueError('Model returned an SSE error event')
                    if chunk.get('usage') is not None:
                        self.usage = chunk['usage']
                    choices = chunk.get('choices') or []
                    if choices:
                        choice = choices[0]
                        delta = choice.get('delta') or {}
                        if delta.get('content'):
                            content.append(delta['content'])
                        tool_calls = tool_calls or bool(delta.get('tool_calls'))
                        self.finish_reason = choice.get('finish_reason') or self.finish_reason
                yield frame
            if not self.done and self.finish_reason is None:
                raise httpx.RemoteProtocolError('Model stream ended before completion')
        except BaseException as exc:
            await self._close(error=type(exc).__name__)
            raise

        await self._close()
        reason = _format_repair_reason(''.join(content), tool_calls, self.finish_reason)
        if self.repair and reason:
            retry = await self.repair(reason)
            if retry is not None:
                try:
                    retry.raise_for_status()
                    if not isinstance(retry.stream, AuditedModelStream):
                        raise httpx.RemoteProtocolError('Model format repair did not return SSE')
                    async for frame in retry.aiter_bytes():
                        yield frame
                finally:
                    await retry.aclose()
                return
        if done_frame:
            yield done_frame

    async def _close(self, error=None):
        if self.closed:
            return
        self.closed = True
        self.transport.streams.discard(self)
        state = self.transport.state
        try:
            payload = dict(stream=True, chunks=self.chunks, usage=self.usage,
                           finish_reason=self.finish_reason, done=self.done)
            if error is not None:
                payload['error'] = error
            path = state.save(f'responses/{self.request_id}.json', payload)
            if error is None or self.usage is not None:
                state.result.usage.append(self.usage)
                state.event(dict(event='model_request_completed', request_id=self.request_id,
                                 response_path=path, usage=self.usage, status=self.response.status_code))
            if error is not None:
                state.event(dict(event='model_request_failed', request_id=self.request_id,
                                 response_path=path, error=error), checked=False)
        finally:
            try:
                await self.response.aclose()
            finally:
                state.event(dict(event='phase_end', operation_id=self.operation))

    async def aclose(self):
        await self._close(error='stream_closed')


class AuditTransport(httpx.AsyncBaseTransport):
    """Audit JSON and SSE model responses at the HTTP boundary."""
    def __init__(self, state: TaskState, transport=None):
        self.state = state
        self.inner = transport or httpx.AsyncHTTPTransport()
        self.format_repaired = False
        self.streams = set()

    async def handle_async_request(self, request):
        response = await self._send(request)
        if (FINISH_REVIEW.get() is not None or isinstance(response.stream, AuditedModelStream)
                or self.format_repaired or not response.is_success):
            return response
        choices = response.json().get('choices') or []
        if choices:
            choice = choices[0]
            message = choice.get('message', {})
            reason = _format_repair_reason(message.get('content') or '', message.get('tool_calls'),
                                           choice.get('finish_reason'))
            if reason:
                repaired = await self._repair(request, reason)
                if repaired is not None:
                    return repaired
        return response

    async def _repair(self, request, reason):
        if self.state.finish is not None or self.format_repaired or self.state.meter.requests >= self.state.meter.limits.max_requests:
            return None
        self.format_repaired = True
        self.state.event(dict(event='tool_format_repair', reason=reason))
        return await self._send(request, repair_reason=reason)

    async def _send(self, request, repair_reason=None):
        state = self.state
        body = json.loads(await request.aread())
        request_id = state.next_id('request')
        review_images = FINISH_REVIEW.get()
        if review_images is not None:
            context_audit = dict(purpose='finish_review', images=review_images)
            state.save(f'context/{request_id}.json', context_audit)
        else:
            operation = state.next_id('context')
            state.event(dict(event='phase_start', phase='context_window', operation_id=operation))
            try:
                wall, online = state.meter.times()
                limits = state.meter.limits
                body, context_audit = state.context.assemble(body,
                    requests_completed=state.meter.requests, motion_generation=state.motion_generation,
                    budget_remaining=dict(
                        requests_after_this=max(0, limits.max_requests - state.meter.requests - 1),
                        wall_seconds=round(max(0., limits.wall_seconds - wall), 1),
                        online_seconds=round(max(0., limits.online_seconds - online), 1)))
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
        if repair_reason:
            body['messages'][0]['content'] += (
                '\nThe previous response did not execute a tool. '
                'Call a native tool to advance the task, or use stop(finish=true) to report '
                'the actual outcome if it is time to end the task.')
        encoded = json.dumps(body, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
        headers = {k:v for k,v in request.headers.items() if k.lower() != 'content-length'}
        original_request = request
        request = httpx.Request(request.method, request.url, headers=headers,
                                content=encoded, extensions=request.extensions)
        image_ids = [r['image_id'] for r in context_audit['images']]
        path = f'requests/{request_id}.json'
        state.event(dict(event='model_request_started', request_id=request_id,
                         request_path=path, image_ids=image_ids))
        state.save(path, body)
        if review_images is None:
            state.sent_images.update(image_ids)
        operation = state.next_id('api')
        state.event(dict(event='phase_start', phase='model', operation_id=operation))
        response = None
        streaming = False
        try:
            response = await self.inner.handle_async_request(request)
            headers = {k: v for k, v in response.headers.items()
                       if k.lower() not in ('content-encoding', 'content-length')}
            content_type = response.headers.get('content-type', '').split(';', 1)[0].strip().lower()
            if response.is_success and content_type == 'text/event-stream':
                async def repair(reason):
                    return await self._repair(original_request, reason)

                stream = AuditedModelStream(self, request_id, operation, response,
                                            repair if repair_reason is None else None)
                forwarded = httpx.Response(response.status_code, headers=headers, stream=stream,
                                           request=request, extensions=response.extensions)
                self.streams.add(stream)
                streaming = True
                return forwarded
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
            return httpx.Response(response.status_code, headers=headers, content=raw, request=request)
        except BaseException as exc:
            state.event(dict(event='model_request_failed', request_id=request_id,
                             error=type(exc).__name__), checked=False)
            raise
        finally:
            if not streaming:
                try:
                    if response is not None:
                        await response.aclose()
                finally:
                    state.event(dict(event='phase_end', operation_id=operation))

    async def aclose(self):
        try:
            for stream in tuple(self.streams):
                await stream.aclose()
        finally:
            await self.inner.aclose()

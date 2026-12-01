"""Execute a configured robot task without a chat UI or HTTP service."""

import asyncio
from contextlib import aclosing
from functools import partial
import json
import os
from pathlib import Path
from typing import Sequence
from uuid import uuid4

import httpx
from openai import AsyncOpenAI

from agno.exceptions import ModelProviderError
from agno.run.agent import RunEvent, RunOutput

from .definition import create_agent
from .finish_confirmation import requested_distance, requested_waypoint, verify_target
from .tools.publish_velocity import velocity_lifespan
from .tools.publish_velocity import close_velocity
from .tools.stop import stop
from .config import PROJECT_DIR, ROOM_MEMORY_LAYOUT
from .ros_transport import cancel_tool_processes
from .task_state import AuditTransport, CURRENT_TASK, TaskAbort, TaskResult, TaskState
from evaluation.contracts import RunLimits
from evaluation.request_profile import formal_request_profile
from evaluation.runner import BudgetExceeded
from spatial_memory.snapshot import Snapshot
from spatial_memory.memory import MemoryView, POLICIES
from .tools.get_observation import get_observation


EXECUTION_KIND = 'real'
def _configured_base_model():
    allowed = json.loads((PROJECT_DIR / 'configs/model_allowlist.json').read_text())['allowed_base_models']
    configured = os.getenv('QWEN_MODEL', '').casefold()
    # Spark serves the base name without the Hugging Face organization prefix.
    return next((model for model in allowed if configured in
                 (model.casefold(), model.rsplit('/', 1)[-1].casefold())), None)


MODEL_BASE_ID = _configured_base_model()
RESEARCH_CAPABILITIES = frozenset({'snapshot_pin', 'structured_terminal', 'phase_events',
                                   'model_usage', 'cooperative_cancellation', 'policy_scope',
                                   'bounded_image_history'})


async def _invoke(agent, task, session_id, images=None, stream_event_sink=None):
    media = {'images':images} if images is not None else {}
    if stream_event_sink is None:
        return await agent.arun(task, session_id=session_id, stream=False, stream_events=False, **media)

    output = None
    model_running = False
    stream = agent.arun(task, session_id=session_id, stream=True, stream_events=True,
                        yield_run_output=True, **media)
    async with aclosing(stream):
        async for update in stream:
            if isinstance(update, RunOutput):
                output = update
            elif update.event == RunEvent.run_error.value:
                # Agno streams RunError without yielding a final RunOutput.
                raise ModelProviderError(message=str(update.content or 'Agno stream failed'))
            elif update.event == RunEvent.run_content.value:
                if model_running and isinstance(update.content, str) and update.content:
                    stream_event_sink(dict(event=update.event, content=update.content))
            elif update.event in (RunEvent.model_request_started.value, RunEvent.model_request_completed.value):
                model_running = update.event == RunEvent.model_request_started.value
                stream_event_sink(dict(event=update.event))
            elif update.event in (RunEvent.tool_call_started.value, RunEvent.tool_call_completed.value,
                                   RunEvent.tool_call_error.value) and update.tool is not None:
                stream_event_sink(dict(event=update.event, tool_name=update.tool.tool_name))
    if output is None:
        raise RuntimeError('Agno stream ended without a final RunOutput')
    return output


async def _within_budget(operation, state):
    """Check elapsed budgets while awaiting an API or tool, including failures."""
    work = asyncio.create_task(operation)
    try:
        while not work.done():
            await asyncio.wait([work], timeout=.02)
            state.meter.check()
        state.meter.check()
        return work.result()
    finally:
        if not work.done():
            work.cancel()
        await asyncio.gather(work, return_exceptions=True)


async def astart_task(
    task: str, *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    policy: str = 'development',
    snapshot_path: str | Path | None = None,
    snapshot_id: str | None = None,
    run_id: str | None = None,
    session_id: str | None = None,
    limits: RunLimits | dict | None = None,
    event_sink=None,
    stream_event_sink=None,
    artifact_dir: str | Path | None = None,
) -> TaskResult:
    """Run one native Agno task, audit it, and always attempt bounded cleanup.

    Research policies share a pinned snapshot and a task-local authorized view.
    Development mode retains the existing full memory query.
    Cancellation returns a persisted cancelled TaskResult after cleanup.
    """
    limits = limits if isinstance(limits, RunLimits) else RunLimits(**(limits or {}))
    run_id = run_id or uuid4().hex
    session_id = session_id or uuid4().hex
    # Evaluator owns artifact_dir/result.json. This task owns a child directory.
    base = Path(artifact_dir) if artifact_dir else PROJECT_DIR / 'results' / 'tasks'
    root = base / ('task-' + uuid4().hex)
    result = TaskResult(run_id=run_id, session_id=session_id, policy=policy,
                        artifact_dir=str(root.resolve()))
    state = TaskState(result, limits, event_sink)
    state.completion_distance_m = requested_distance(task)
    state.completion_waypoint = requested_waypoint(task)
    token = CURRENT_TASK.set(state)
    output = None
    try:
        profile = formal_request_profile(policy, snapshot_id, os.getenv('QWEN_MODEL', ''),
                                         os.getenv('QWEN_BASE_URL', ''))
        if profile:
            state.save('request_profile.json', profile)
        state.save('config.json', dict(task=task, instructions=instructions, skill_paths=skill_paths,
            skill_names=skill_names, tool_names=[getattr(t, '__name__', type(t).__name__) for t in tools] if tools is not None else 'default',
            run_id=run_id, session_id=session_id, policy=policy, snapshot_path=snapshot_path,
            snapshot_id=snapshot_id, limits=limits.to_dict(), model=os.getenv('QWEN_MODEL'),
            endpoint=os.getenv('QWEN_BASE_URL', '').split('?')[0].split('@')[-1]))
        if policy not in ('development', *POLICIES):
            result.termination_reason = 'invalid_policy'
        elif _configured_base_model() is None:
            result.termination_reason = 'model_not_allowed'
        else:
            async def execute():
                operation = state.next_id('load')
                state.event(dict(event='phase_start', phase='input_loading', operation_id=operation))
                try:
                    path = snapshot_path or os.getenv('ROOM_MEMORY_SNAPSHOT') or (
                        PROJECT_DIR / 'memory' / ROOM_MEMORY_LAYOUT / 'snapshot_v1')
                    state.snapshot = Snapshot(path, snapshot_id=snapshot_id, verify=False)
                    result.snapshot_path = str(state.snapshot.root)
                    result.snapshot_id = state.snapshot.manifest['snapshot_id']
                    state.save('snapshot.json', state.snapshot.manifest)
                finally:
                    state.event(dict(event='phase_end', operation_id=operation))
                task_input, images = task, None
                if policy in POLICIES:
                    if state.snapshot.manifest['schema_version'] != 2:
                        raise ValueError('research_requires_v2_snapshot')
                    observation = await state.tool_hook('get_observation', get_observation, {'direction':'front'})
                    metadata = json.loads(observation.content)
                    if not observation.images or metadata.get('pose') is None:
                        raise ValueError('initial_observation_unavailable')
                    operation = state.next_id('retrieve')
                    state.event(dict(event='phase_start', phase='retrieval', operation_id=operation))
                    try:
                        state.memory_view = MemoryView(state.snapshot, policy, task, metadata['pose'])
                        state.audit_memory('initial', details={'ranking':state.memory_view.ranking, 'pose':metadata['pose']})
                    finally:
                        state.event(dict(event='phase_end', operation_id=operation))
                    images = observation.images
                    task_input = task + '\n<initial_observation>\n' + observation.content + '\n</initial_observation>'
                state.context.task_input = task_input
                agent = create_agent(instructions=instructions, skill_paths=skill_paths,
                                     skill_names=skill_names, tools=tools)
                agent.tool_hooks = [state.tool_hook]
                if state.memory_view is not None:
                    # Even an explicitly reused ID cannot import a prior
                    # policy's semantic text or media from sessions.db.
                    agent.add_history_to_context = False
                    agent.db = None
                    agent.instructions.append('The room_memory JSON is the authorized prior for this task. '
                        'Query only returns this view plus public geometry; expand=true requests one additional '
                        'room only when allowed. Public region IDs do not imply room use. Objects are not robot '
                        'standpoints. Connection records do not prove live traversability. If no semantic match '
                        'exists, explore public geometric points and use current RGB.')
                    agent.instructions.append('When the target object matches an authorized ID, call '
                        'approach_target(object_id=...) directly. It plans a cross-room route to a free '
                        'viewpoint and returns a fresh front image. navigate_to(x,y) is for waypoints.')
                # Native tool_calls need the complete JSON envelope. A token
                # stop on </tool_call> can truncate the provider's tool message.
                agent.model.stop = None
                agent.model.retries = 0
                agent.retries = 0
                if profile:
                    agent.model.temperature = profile['temperature']
                    agent.model.top_p = profile['top_p']
                    agent.model.seed = profile['seed']
                    agent.model.max_completion_tokens = None
                    agent.model.extra_body = profile['extra_body']
                agent.instructions.append('End the task by calling stop(enabled=false, finish=true, '
                    'outcome="completed" or "incomplete", report=...). For completed, cite the '
                    'image_id of a get_observation frame you have seen after the last movement. '
                    'A doorway scan turns again after its images; take a final front view before completing.')
                agent.instructions.append('Only the latest observation group and its latest matching projection '
                    'images are attached in current_images, with explicit source frame IDs and image order. '
                    'Use task_progress for measured state, navigation feedback and remaining budget. '
                    'Reuse the latest image and any applicable measurement returned by a tool.')
                if state.completion_distance_m is not None:
                    agent.instructions.append(
                        f'For a completed find-object task, cite the latest image with the target within '
                        f'{state.completion_distance_m:g} m. Reuse the distance from approach_target '
                        'or use pose_projection on the target in that image. The stop tool also checks '
                        'target identity using one request from the task budget. Reserve that request '
                        'when submitting completion. If the evidence is rejected, use a better view '
                        'or explicitly finish incomplete.')
                http_client = httpx.AsyncClient(transport=AuditTransport(state))
                # Public client injection keeps a single native OpenAILike model.
                client = AsyncOpenAI(api_key=os.environ['QWEN_API_KEY'],
                    base_url=os.environ['QWEN_BASE_URL'], http_client=http_client, max_retries=0)
                agent.model.async_client = client
                state.verify_target = partial(verify_target, client, agent.model.id, task,
                    cache_salt=profile['extra_body']['cache_salt'] if profile else None)
                async with client:
                    return await _invoke(agent, task_input, session_id, images=images, stream_event_sink=stream_event_sink)
            output = await _within_budget(execute(), state)
            state.save('agent_output.json', output.to_dict())
            result.report = str(output.content or '')
            status = str(getattr(output.status, 'value', output.status)).lower()
            if status == 'cancelled':
                result.status, result.termination_reason = 'cancelled', 'sdk_cancellation'
            elif status == 'error':
                result.status, result.termination_reason = 'failed', 'api_error'
            elif state.finish is None:
                result.status, result.termination_reason = 'incomplete', 'missing_finish'
            else:
                finish = state.finish
                result.requested_finish = True
                result.report = finish['report']
                for field in ('confirmation_image_id', 'confirmation_observation_id', 'stop_observation_id',
                              'episode', 'capture_session_id', 'completion_evidence'):
                    setattr(result, field, finish[field])
                if not finish['stopped']:
                    result.status, result.termination_reason = 'failed', 'finish_stop_failed'
                elif finish['outcome'] == 'incomplete':
                    result.status, result.termination_reason = 'incomplete', 'explicit_finish'
                else:
                    result.status, result.termination_reason = 'completed', 'explicit_finish'
    except TaskAbort as exc:
        result.status = 'budget_exhausted' if isinstance(exc.cause, BudgetExceeded) else 'failed'
        result.termination_reason = str(exc.cause) if isinstance(exc.cause, BudgetExceeded) else 'event_sink_error'
        state.save('abort.json', {'type': type(exc.cause).__name__, 'message': str(exc.cause)})
    except BudgetExceeded as exc:
        result.status, result.termination_reason = 'budget_exhausted', str(exc)
    except asyncio.CancelledError:
        result.status, result.termination_reason = 'cancelled', 'external_cancellation'
    except Exception as exc:
        result.status = 'failed'
        result.termination_reason = 'api_error' if isinstance(exc, ModelProviderError) else 'execution_error'
        state.save('error.json', {'type': type(exc).__name__, 'message': str(exc)})
    finally:
        state.close_phases()
        wall, online = state.meter.times()
        state.frozen = True
        result.model_requests = state.meter.requests
        result.usage_complete = len(result.usage) == result.model_requests and all(u is not None for u in result.usage)
        result.timings = dict(wall_seconds=wall, online_seconds=online, motion_seconds=wall-online,
                              phases=dict(state.phase_seconds), tools=dict(state.tool_seconds))
        cleanup_start = state.meter.clock()
        if event_sink is not None:
            # The evaluator can freeze the decision clock while the independent stop completes.
            terminal = {key: value for key, value in result.to_dict().items()
                        if key not in ('report', 'cleanup_stop', 'acceptance') and value is not None}
            try:
                event_sink(dict(event='agent_terminal', status=result.status, result=terminal,
                                wall_seconds=wall, online_seconds=online))
            except Exception as exc:
                state.save('terminal_event_error.json', {'type':type(exc).__name__,'message':str(exc)})
                result.status, result.termination_reason = 'failed', 'event_sink_error'
        try:
            await cancel_tool_processes(state)
            await close_velocity()
        except Exception as exc:
            state.save('process_cleanup_error.json', {'type': type(exc).__name__})
        try:
            result.cleanup_stop = await asyncio.wait_for(stop(enabled=False), timeout=15.)
        except Exception as exc:
            result.cleanup_stop = dict(status='failed', error=type(exc).__name__)
        finally:
            # Includes cleanup's own timed-out subprocess if necessary.
            try:
                await cancel_tool_processes(state)
            except Exception as exc:
                state.save('final_process_cleanup_error.json', {'type': type(exc).__name__})
            finally:
                result.timings['cleanup_seconds'] = state.meter.clock()-cleanup_start
                if result.cleanup_stop is not None:
                    for field in ('episode', 'capture_session_id'):
                        if getattr(result, field) is None:
                            setattr(result, field, result.cleanup_stop.get(field))
                state.save('result.json', result.to_dict())
                CURRENT_TASK.reset(token)
    return result


def start_task(
    task: str, *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    policy: str = 'development',
    snapshot_path: str | Path | None = None,
    snapshot_id: str | None = None,
    run_id: str | None = None,
    session_id: str | None = None,
    limits: RunLimits | dict | None = None,
    event_sink=None,
    stream_event_sink=None,
    artifact_dir: str | Path | None = None,
) -> TaskResult:
    """Synchronous counterpart; use astart_task from an existing event loop."""
    return asyncio.run(astart_task(task, instructions=instructions, skill_paths=skill_paths,
        skill_names=skill_names, tools=tools, policy=policy, snapshot_path=snapshot_path,
        snapshot_id=snapshot_id, run_id=run_id, session_id=session_id, limits=limits,
        event_sink=event_sink, stream_event_sink=stream_event_sink, artifact_dir=artifact_dir))


async def arun_task(
    task: str,
    *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    session_id: str | None = None,
    policy: str | None = None,
    snapshot_id: str | None = None,
    run_id: str | None = None,
    limits: dict | None = None,
    event_sink=None,
    stream_event_sink=None,
    artifact_dir: str | Path | None = None,
    snapshot_path: str | Path | None = None,
) -> RunOutput | dict:
    if any(value is not None for value in (policy, snapshot_id, run_id, limits, event_sink, artifact_dir, snapshot_path)):
        return (await astart_task(task, instructions=instructions, skill_paths=skill_paths,
            skill_names=skill_names, tools=tools, session_id=session_id,
            policy=policy or 'development', snapshot_id=snapshot_id, snapshot_path=snapshot_path,
            run_id=run_id, limits=limits, event_sink=event_sink, stream_event_sink=stream_event_sink, artifact_dir=artifact_dir)).to_dict()
    agent = create_agent(
        instructions=instructions, skill_paths=skill_paths,
        skill_names=skill_names, tools=tools,
    )
    async with agent.model.get_async_client(), velocity_lifespan():
        return await _invoke(agent, task, session_id, stream_event_sink=stream_event_sink)


def run_task(
    task: str,
    *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    session_id: str | None = None,
    policy: str | None = None,
    snapshot_id: str | None = None,
    run_id: str | None = None,
    limits: dict | None = None,
    event_sink=None,
    stream_event_sink=None,
    artifact_dir: str | Path | None = None,
    snapshot_path: str | Path | None = None,
) -> RunOutput | dict:
    return asyncio.run(arun_task(
        task, instructions=instructions, skill_paths=skill_paths,
        skill_names=skill_names, tools=tools, session_id=session_id,
        policy=policy, snapshot_id=snapshot_id, run_id=run_id, limits=limits,
        event_sink=event_sink, stream_event_sink=stream_event_sink, artifact_dir=artifact_dir, snapshot_path=snapshot_path,
    ))

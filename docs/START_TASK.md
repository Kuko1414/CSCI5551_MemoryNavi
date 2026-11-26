# Task lifecycle entrypoint

`agent.start_task()` and `agent.astart_task()` execute one native Agno agent and
return a `TaskResult`. `main.py` uses the same entrypoint. The old
`run_task/arun_task` calls still return `RunOutput` when no research arguments
are supplied; supplying research arguments returns the structured dictionary.

```python
from agent import start_task

result = start_task(
    "Observe the target, report what happened, and finish by stopping.",
    snapshot_path="memory/complete_apartment/snapshot_v1",
    policy="development",
    limits={"max_requests": 40, "wall_seconds": 1200, "online_seconds": 720},
)
print(result.status, result.termination_reason, result.artifact_dir)
```

Install the [snapshot image package](SPATIAL_MEMORY_V2.md) before using the full
apartment. A task loads and validates the snapshot once, pins its resolved
version, and uses that object for all room-memory queries. No global environment
variable is changed. A missing image/hash error produces a failed task and a
separate cleanup-stop attempt. Each new call creates a fresh session unless the
operator explicitly supplies `session_id`. Research policies isolate database
history even when an ID is explicitly reused.

`task_only`, `complete` and `selective` now share a pinned v2 snapshot and a
task-local authorized view. Each starts with the same front observation and
injects its actual memory JSON before every native HTTP request. Empty queries,
IDs and keywords cannot bypass that view; selective expansion grants one room
at a time. See [memory policies and input examples](MEMORY_POLICIES.md).
`development` retains the existing full-memory query. Unknown policies return
`failed/invalid_policy`. All four structured modes now apply the same
[four-image/four-round context window](CONTEXT_WINDOW.md); research interface
preflight includes `bounded_image_history`. A passing interface preflight does
not certify live navigation or a frozen experiment profile.

In structured tasks, a public waypoint move returns a front observation.
`approach_target` and `recover_navigation` also return a front observation.
The agent can use these images directly for its next decision. Known-object
approaches return the distance from the capture pose to the authorized
snapshot boundary. `task_progress` reports the last navigation result and
the remaining request, online and wall-clock budgets.

When the task specifies a distance to an authorized object, pass it as
`approach_target(object_id=..., within_distance_m=...)`. Nav2 can stop for a
fresh view once feedback places the robot within that range and facing the
object. When one existing lidar-checked forward step can close the remaining
gap, the approach tool can use that step and then measure
`within_requested_distance` at the final capture pose. The agent checks the
new image and the measured distance before submitting its outcome.

For a waypoint, `goal_occupied` reports a collision with the live costmap at
the requested pose. `task_progress.blocked_waypoint` keeps this evidence
available after local recovery. The agent can choose a nearby observation
point and report whether it reached the original waypoint.

## Live progress

`main.py` streams visible model text and tool start/completion to stderr. The
final `TaskResult` is printed as JSON on stdout after cleanup. Pass
`--no-stream` to use the buffered response.

Python callers opt in with a synchronous `stream_event_sink` callback, for
example `start_task(task, stream_event_sink=print)`. Updates include
`RunContent` with a text fragment, `ModelRequestStarted` and
`ModelRequestCompleted`, and `ToolCallStarted`, `ToolCallCompleted` or
`ToolCallError` with the tool name. Use the returned `TaskResult` to determine
the task outcome. The evaluator uses `event_sink` to receive budget and phase
events.

## Terminal record

The model ends its task with:

```python
stop(enabled=False, finish=True, outcome="completed",
     image_id="img_<capture-session>_e<episode>_o<observation>",
     report="Actual observations, measured distance, and remaining limitations")
```

`outcome` defaults to `incomplete`. The confirmation must have been returned by
`get_observation` or a tool that obtains a front observation. It must be in
the latest observation group, have been sent in an actual model request, and
have been captured after the last motion in the same capture session/episode.
A numeric `observation_id` resolves
only when unambiguous among seen frames. Doorway images precede the final
restoration turn; take a fresh front observation before declaring completion.
Parking's newly captured frame is saved as `stop_observation_id`.
A task that specifies distance to the target boundary needs a measurement
from the cited frame. Reuse an authorized object's boundary distance from
`approach_target`, or use `pose_projection` on the target's box. The runtime
checks the measured distance against the task before asking the same model
to verify the target from the task text and the cited view. A projection
review uses the annotated frame and its crop. The review consumes a request
from the existing task budget and its verdict is reused for identical
evidence. Accepted results include the measurement and verdict in
`completion_evidence`.

A rejected confirmation leaves the robot stopped and the task open so the
agent can get a fresh observation or explicitly finish incomplete. An
unsuccessful stop also leaves the task open.

| Trigger | Status / reason |
|---|---|
| Valid explicit completion | `completed / explicit_finish` |
| Explicit incomplete finish | `incomplete / explicit_finish` |
| Missing or stale confirmation | Tool returns `finish_rejected=invalid_confirmation` |
| Missing measurement or target outside the requested distance | Tool returns `missing_target_distance` or `target_distance_exceeded` |
| Target uncertain or contradicted by the submitted image | Tool returns `finish_rejected=visual_target_unconfirmed` |
| Visual review unavailable | Tool returns `finish_rejected=visual_review_unavailable` |
| Agent returns without finish | `incomplete / missing_finish` |
| Provider failure / SDK error status | `failed / api_error` |
| Other execution exception | `failed / execution_error` |
| External cancellation | `cancelled / external_cancellation` |
| Request, total or online budget | `budget_exhausted / <limit>` |

`completed` records the model's structured declaration. Independent navigation
acceptance remains separate (`acceptance=null` until evaluation); distance,
contact, physical stop and target visibility must still be scored independently.
The coroutine handles cancellation, persists a cancelled result and returns it
after cleanup. Invalid limit configuration is rejected before task creation.

## Budget, artifacts and cleanup

Defaults are 40 HTTP attempts, 1200 seconds total and 720 seconds online. Requests
are counted before network send, including failed requests. SDK retries are
disabled so every attempt is explicit. The public `AsyncOpenAI` client contains
a thin HTTP transport that stores serialized requests, responses and provider
usage while retaining native `OpenAILike` and tool calls. Streamed response
archives contain the SSE data chunks, finish reason and usage. The model phase
closes before the next tool runs. An interrupted response retains its partial
archive, with usage if the provider reported it. The one-time format repair
for an empty or pseudo-tool response consumes an existing request slot.

ROS tools stream actual action/settling intervals to the host. Unclassified
startup, snapshot loading, capture, encoding, projection, parsing and transport
time counts as online; incomplete action intervals are conservatively counted
online. Custom tools that move must provide the same execution-phase events;
unmeasured time is never deducted. Wall/online checks run during API/tool waits.
Cleanup time is measured separately after freezing the task outcome.

Each invocation owns `artifact_dir/task-<uuid>/` (default parent `results/tasks`):

- `config.json`, pinned `snapshot.json`, `agent_output.json`, `result.json`;
- `requests/`, `responses/`, `tools/`, `images/`, `events.jsonl`;
- `memory/` canonical request JSON, record IDs, byte counts and query/grant audits
  for research policies;
- `context/` actual image references, retained decision/tool-call IDs and progress;
- cleanup results and failures when applicable.

Headers and credential configuration are excluded; known environment secrets
are redacted from saved content. Request JSON retains actual image data, and
images are also archived separately. Actual requests retain at most four native
images and four complete decision rounds, plus the pinned task, instructions,
measured progress and policy memory. Raw tool/model logs remain complete.

Exit first terminates registered ROS tool processes in the selected runtime and
their host clients, then closes continuous velocity publication and attempts a
motor-disable/active-action cancellation stop. The latter is bounded at 15
seconds and recorded as `cleanup_stop`, including failures. It cannot change the
task into a completion. No simulator/model service is started by this API.

The evaluator may pass a synchronous `event_sink`; events use the existing
`BudgetMeter` contract. Native Agno can convert ordinary tool exceptions into
tool results, so lifecycle aborts cross that SDK boundary explicitly and become
a structured failure or budget terminal at the task boundary.

## Validation

On 2026-11-18, 38 tests passed in an offline Linux CPU container, covering the
native Agno/OpenAILike protocol with fake HTTP/ROS responses, task terminals,
in-flight budgets/cancellation, stale confirmation rejection, stop failures,
usage, sync/legacy adapters, streamed timing, real test-process termination,
snapshot handoff and the existing evaluation runner/watchdog. Evidence:
`results/start_task_20261118/verified_tests.xml` and `verified_cases/`.
These are development tests; no remote model request, live ROS stop or navigation
episode was run in this validation.

The subsequent policy integration passed 58 related tests, including real SQLite
history isolation and actual native request capture. See [policy validation](MEMORY_POLICIES.md#完整公寓输入实例与验收)
and `results/memory_policies_20261118/verified_tests.xml`. It adds offline input
evidence, with no remote model requests or navigation episodes.

The context-window integration passed 74 related offline tests with no skips,
including four separate 40-cycle observation/projection runs (324 serialized
requests) and full-memory auditing after history trimming. See the
[context contract](CONTEXT_WINDOW.md) and `results/context_window_20261118/`.
No live model navigation is claimed by those tests.

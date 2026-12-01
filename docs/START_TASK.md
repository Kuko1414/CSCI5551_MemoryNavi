# Task lifecycle entrypoint

当前入口为 `main.py`、`start_task`、`astart_task` 和评价 worker 的 `arun_task`。演示默认 selective，默认流式输出；三种策略分别建立任务内历史。 参见[课程版用法](../README.md)。

以下为开发期间的历史记录。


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

## Terminal record

The model ends its task with:

```python
stop(enabled=False, finish=True, outcome="completed",
     image_id="img_<capture-session>_e<episode>_o<observation>",
     report="Actual observations, measured distance, and remaining limitations")
```

`outcome` defaults to `incomplete`. The confirmation must have been returned by
`get_observation` or a navigation tool, sent in an actual model request, and
belong to the latest observation group captured after the last motion in the
same capture session and episode. A numeric `observation_id` resolves only when
unambiguous among seen frames. Doorway images precede the final
restoration turn; take a fresh front observation before declaring completion.
Parking's newly captured frame is saved as `stop_observation_id` and cannot
substitute for a seen confirmation. An unsuccessful stop does not end Agno's run.

For find-object instructions with an explicit target range, reuse the distance
from a matching authorized object returned by `approach_target`, or measure the
target box in the current frame with `pose_projection`. The tool checks the
distance and sends the cited view plus the public instruction to the configured
model to verify the target's identity. The review consumes a request from the
task budget and reuses a previous verdict on identical evidence. A completed
result records the measurement and verdict in `completion_evidence`.

A rejected confirmation leaves the robot parked and returns `finish_rejected`
to the Agent. It can use a better observation or explicitly finish incomplete
with the reason. That outcome can be submitted without a confirmation frame.

| Trigger | Status / reason |
|---|---|
| Valid explicit completion | `completed / explicit_finish` |
| Explicit incomplete finish | `incomplete / explicit_finish` |
| Agent returns without finish | `incomplete / missing_finish` |
| Provider failure / SDK error status | `failed / api_error` |
| Other execution exception | `failed / execution_error` |
| External cancellation | `cancelled / external_cancellation` |
| Request, total or online budget | `budget_exhausted / <limit>` |

`completed` records the accepted structured finish. Independent navigation
acceptance remains separate (`acceptance=null` until evaluation); distance,
contact, physical stop and target visibility must still be scored independently.
The coroutine handles cancellation, persists a cancelled result and returns it
after cleanup. Invalid limit configuration is rejected before task creation.

## Budget, artifacts and cleanup

Defaults are 40 HTTP attempts, 1200 seconds total and 720 seconds online. Requests
are counted before network send, including failed requests. SDK retries are
disabled so every attempt is explicit. The public `AsyncOpenAI` client contains
a thin HTTP transport that stores serialized request/response bodies and raw
usage while retaining native `OpenAILike` and tool calls.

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

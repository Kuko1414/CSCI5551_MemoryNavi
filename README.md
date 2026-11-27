# Selective Room Memory for Indoor Robot Navigation

A CSCI5551 project studying whether selective room memory reduces the cost of actual cross-room navigation. [Chinese guide](README.zh-CN.md) · [Research intent](PROJECT_INTENT.md) · [Progress and evidence](PROGRESS.md)

## Phase D teammate handoff

Start with the four anonymous pilot items. Commit the completed labels CSV to `work/phase-d-teammate`. The task sheet also includes the earlier T01 agent inputs for the policy audit. [Review the images](evaluation/phase_d/review-pilot/README.md) · [Teammate tasks and submission](docs/plans/PHASE_D_TEAMMATE_PLAN.md)

## Current baseline

Phase D plans a fresh 12-run pilot and 60 matched trials on the same Spark model and apartment. Its proposed execution commit, `8c34d1f`, includes the tested C01–C03 agent and timeout accounting fix. The team will use the pilot to set this version’s shared online budget. [Phase D tasks and acceptance criteria](docs/plans/PHASE_D_PLAN.md)

The agent uses Qwen3.6-35B-A3B on Spark, native Agno tool calls, RGB-D projection and Nav2 through a ROS container. MCP migration remains deferred. The latest development retest covers cross-room navigation, visual confirmation and decisions after a timeout. [Phase C retest](docs/PHASE3_AGENT_RETEST_2026-11-26.md)

The active `complete_apartment` is the **tested research version** of Webots R2025a's apartment: opened doors, removed roof, 32 ms physics, and its matching exported map. The upstream original remains in `assets/worlds/upstream/`; `complete_apartment_official.wbt` preserves the earlier main attachment. Provenance is recorded in [assets/sources.json](assets/sources.json).

The November 12 qualification found three unambiguous successes out of five navigation trials, no contacts across seven trials, a 32-image API limit failure, and a sofa/armchair task ambiguity. Explicit final stopping and heading restoration still have known limitations. See the [qualification report](docs/AGENT_RETEST_2026-11-12.md). These are development results, not formal three-policy results.

## Phase two development history

The [formal run guide](docs/PHASE2_FORMAL_RUNS.md) covers the frozen Spark profile, paired pilot, budget calculation and blinded visibility review. Live completion counts are recorded in [PROGRESS](PROGRESS.md).

Phase two compares `task_only`, `complete`, and `selective` memory with the same model and executor: **12 pilot runs + 60 matched trials**. The `work/phase2-memory` implementation now provides a versioned apartment snapshot, synchronized image IDs, shared approach geometry, 14 candidate tasks, and an independent evaluation runner. The snapshot contains 8 regions, 194 objects and 240 RGB-D bundles; 37 objects have visually verified evidence. Full images ship separately in a checksummed archive; install it before loading the real snapshot in a new checkout. A small synthetic fixture is included in Git.

The task lifecycle, three actual memory inputs and policy-scoped queries are implemented. The policy integration passed 58 offline regressions; full-apartment native request captures contain 0, 194 and 75 semantic objects for task-only, complete and selective respectively. See [memory policies and reproducible examples](docs/MEMORY_POLICIES.md). Structured tasks apply a [four-image/four-round context window](docs/CONTEXT_WINDOW.md) and expose [one bounded navigation recovery](docs/NAVIGATION_RECOVERY.md). All six live development runs are complete: navigation success **0/6**, all parked, zero contacts. Four ended without finish after hitting the 8192 output-token cap; two exhausted a task budget. Actual-input, policy and context audits passed. See the [live integration report](PROGRESS.md). This OpenRouter/DeepInfra smoke batch preceded the frozen Spark pilot. All 14 tasks have a planned candidate, but planning is not navigation success. See the [data and image contract](docs/SPATIAL_MEMORY_V2.md), [agent handoff](docs/PHASE2_B345_HANDOFF.md), and [validation report](docs/PHASE2_B345_VALIDATION.md).

On 2026-11-18, the user requested removal of the output-token cap. The agent sends no explicit output-token limit and uses the model service's defaults and available context. The six runs above used the archived v1 profile. The progress log records the later retest separately. Test code, diagnostic launchers and raw artifacts are kept locally at the user's request; this source delivery contains the implementation and interface documentation.

Phase two was developed on `work/phase2-memory`. Download the full RGB-D package from the [private handoff release](https://github.com/Kuko1414/CSCI5551_MemoryNavi/releases/tag/phase2-handoff-20261115), then follow the [snapshot installation commands](docs/SPATIAL_MEMORY_V2.md#文件与加载). Repository access is required. The release is for team integration; it does not certify completed navigation experiments.

- [Shared research plan](docs/plans/PHASE2_RESEARCH_PLAN.md)
- [Teammate: agent and memory policies](docs/plans/PHASE2_AI_PLAN.md)
- [Our side: apartment data and independent evaluation](docs/plans/PHASE2_DATA_EVAL_PLAN.md)

## Agent setup

Use Python 3.12 and `uv` on the host. ROS scripts use the container's system Python.

```bash
uv sync --locked
cp .env.example .env
```

Edit `.env` with the model endpoint and credentials. On Spark, the local endpoint is `http://127.0.0.1:8011/v1`, the served model is `qwen3.6-35b-a3b`, and the local API key value can be `local`. Teammates use `http://192.168.8.140:8012/v1` through the GL.iNet Tailscale subnet route with their assigned key. Never commit `.env` or credentials. See [TEAM_API.md](docs/TEAM_API.md).

Linux tool defaults are `ROBOT_RUNTIME=docker`, container `csci5551-room-memory`, and `/usr/local/bin/room-memory-entrypoint`. Override `ROBOT_DOCKER_CONTAINER` and `ROBOT_DOCKER_ENTRYPOINT` for another qualified container. `ROOM_MEMORY_LAYOUT=complete_apartment` must match the running scene.

## Spark robot runtime

The existing Spark setup uses host Webots Flatpak and an ARM64 Ubuntu 22.04 / ROS 2 Humble container. It requires the local base image `memorynavi:humble-uv-20260812`; this is not a generic installation recipe for a fresh machine.

```bash
python3 scripts/bootstrap.py
make robot-up
make status
make sensors
```

Bootstrap builds ROS while preserving the checked-in research world, map, and base configuration. If the Docker image changed, use `python3 scripts/bootstrap.py --recreate` after stopping the project. Start only one stack on domain 55 / Webots port 1235.

`make robot-up` starts the native bridge and Nav2, generates the teammate's native navigation parameters, and loads the source launch file explicitly. It does not start an AI task. For an existing Webots process:

```bash
python3 scripts/project.py switch --layout complete_apartment --robot-only
```

Run a task from the host:

```bash
uv run --locked python main.py "Find the refrigerator in the kitchen, approach it, confirm it in the current image, and stop."
```

`main.py` executes a task and exits with a structured result; it does not start ROS/model services. Without an argument it runs the code-defined room-memory query. The lifecycle entrypoints are `agent.start_task()` and `agent.astart_task()`; see the [task contract](docs/START_TASK.md). Use `--policy task_only`, `--policy complete` or `--policy selective` with an installed v2 snapshot for policy integration. Each structured request retains the latest observation group and matching projection (at most four images), four complete decision rounds, the task and measured progress. Interface capability checks include bounded history; live navigation and experiment profiles still need qualification.

```python
from agent import start_task

result = start_task(
    "Observe without moving, query the known rooms, then finish with an incomplete stop report.",
    policy="development",
    limits={"max_requests": 40, "wall_seconds": 1200, "online_seconds": 720},
)
print(result.status, result.report, result.artifact_dir)
```

Each call constructs the native agent and preloads the selected skill. A new session is the default; development mode can continue database history with an explicit session ID. Research policies always isolate database history, including explicitly reused IDs. Legacy `run_task/arun_task` calls retain their `RunOutput` return type without research arguments. The optional interactive CLI is `uv run --locked python -m agent.cli`; the optional AgentOS service is separate.

Stop the robot and stack:

```bash
python3 scripts/inside.py ros2 service call /set_motion_enabled std_srvs/srv/SetBool "{data: false}"
make stop
```

The service disables motion immediately; the agent's `stop` tool also cancels its active navigation. Logs are in `.runtime/` and run evidence in `results/`.

## Current tools and ROS boundary

| Tool | Behavior |
|---|---|
| `get_observation` | Current RGB, actual pose/frame ID, optional body turns and doorway views; stores matching RGB-D |
| `navigate_to` | Known map coordinates or computed relative motion, executed by Nav2 |
| `recover_navigation` | One measured exit: optional backup up to 0.30 m at 0.05 m/s, one side turn and forward step up to 0.40 m, then park and observe; reports moved/blocked/failed |
| `pose_projection` | Known-point distance, or same-frame RGB bbox/depth projection with a crop and approach point |
| `check_occupation` | Lidar sectors and whole-body local movement estimates |
| `stop` | Motor disable/cancellation; `finish=True` ends the run after stopping |
| `query_room_memory` | Read-only public geometry and authorized semantics; selective `expand=True` adds one room |

Tools run through [run_ros_tool.py](scripts/run_ros_tool.py), which loads the ROS package before exposing sibling tool modules. This prevents the host-only `agent/tools/room_memory.py` toolkit from shadowing ROS in a bind-mounted checkout.

The active velocity chain is Nav2 controller/behaviors → `/cmd_vel_nav` → velocity smoother → `/cmd_vel` → `sim_bridge`. `/set_motion_enabled` is owned by the native bridge. RGB/depth are available through `/observe` and raw camera topics; `/camera/frame_info` supplies a capture-session ID, timestamp, intrinsics and capture transform. Observation tools return the canonical 640×480 JPEG and store the matching raw depth; projection uses that saved frame. Archived frames from another session or episode are rejected by online projection.

Earlier APF, RelativeGoal, compressed-image modules, fixtures, and tests remain in the repository for future alignment. They are **not wired into this native launch**. Their original contract is preserved in [the phase-one contract](docs/plans/INTERFACE_CONTRACT.md); the former complete stack is reproducible from commit `f7fc2de`. Do not run a second velocity owner alongside the native bridge.

## Other deployment targets

The teammate's `compose.simulation.yaml` and `compose.native.yaml` remain available for x86-64 Linux/Windows development. Their Webots image downloads an AMD64 installer and the simulation Compose file includes WSLg-specific mounts; they are not the Spark ARM64 path above. The local/WSL transport options remain available.

## Model service and verification

The existing Spark model service remains managed by `csci5551-qwen36.service`:

```bash
make model-status
make model-start
make model-stop
```

It uses 256K context, one concurrent request, 4 GiB FP8 KV, and a 32-image limit per complete request. See [Qwen deployment](docs/QWEN36_SPARK_DEPLOYMENT.md). The working LAN gateway and systemd configuration are preserved. Flash stays stopped. Allowed model bases remain in [model_allowlist.json](configs/model_allowlist.json).

```bash
make test-local
make test  # ROS container must be running
```

Shipped tests cover existing memory/geometry/scoring, preserved APF and RGB-D logic, clients, and the integration boundary. The teammate's unpublished historical test suite is not included or claimed as rerun. Actual qualification evidence and current limitations remain in PROGRESS.

Plans, tests, and public configuration are versioned. Credentials, weights, sessions, ROS builds, and raw experiment artifacts remain excluded. The original proposal and engineering review are preserved; their older schedules and interfaces are not proof of current implementation.

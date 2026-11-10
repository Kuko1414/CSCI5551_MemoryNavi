# Selective Room Memory for Low-Cost Indoor Robot Navigation

**English** | [简体中文](README.zh-CN.md)

A CSCI5551 course project studying how a robot can select and use known room memories for indoor navigation. The main input is **JSON history memory plus the current RGB image**. Webots provides simulation and ground-truth localization; ROS 2 and Nav2 handle geometric execution.

The current Windows development setup uses **native Webots R2025a with NVIDIA rendering + Docker ROS 2 Humble/Nav2 + one Agno agent**. Formal three-policy experiments use a separate ROS task server.

**Status:** development prototype. Physical navigation and model smoke checks have been recorded, but complete long-task exploration, the two-model pilot, shared budget, and planned 120-run study have not been finalized. `complete_apartment` is a development scene without formal semantic-memory snapshots or scoring tasks. See [project intent](PROJECT_INTENT.md) and [progress and evidence](PROGRESS.md).

## Research scope

Three policies share observations, geometry, grounding, the navigation executor, and stopping rules:

| Policy | Prior semantic memory |
|---|---|
| `task_only` | None; current observations and public geometric exploration points |
| `complete` | All room records |
| `selective` | Current room, retrieved candidate rooms, and required connections; supports further retrieval |

The model makes semantic decisions. Code grounds targets and handles planning, motion, and stopping. Task answers, evaluator-only object identities, and task-specific optimal routes are excluded from online retrieval and model context. Success requires actual navigation and independent scoring.

Experiment VLMs are restricted to `Qwen/Qwen3.6-35B-A3B`, `Qwen/Qwen3.8-27B`, and `Qwen/Qwen3.8-Flash-Next`; see [the model allowlist](configs/model_allowlist.json). Cross-model comparisons describe deployed configurations, including architecture, quantization, and measured resources. MoE total and active parameters are distinct. All current formal profiles remain `formal_ready=false`.

## Quick start: Windows development

Run commands from the repository root. Prerequisites: Windows, PowerShell, Docker Desktop with Linux containers/WSL2, [uv](https://docs.astral.sh/uv/), and access to a Qwen-compatible API.

### 1. Install dependencies and configure the API

```powershell
uv sync --locked
Copy-Item .env.example .env
```

On first setup, edit your local `.env`:

| Variable | Purpose |
|---|---|
| `QWEN_BASE_URL` | Your OpenAI-compatible endpoint, including `/v1` |
| `QWEN_API_KEY` | Your personal API key |
| `QWEN_MODEL` | Model ID actually served by that endpoint |
| `ROBOT_RUNTIME` | `docker` for the current Windows stack |
| `ROBOT_DOCKER_CONTAINER` | `csci5551-native-ros-1` |
| `ROOM_MEMORY_LAYOUT` | `complete_apartment`, `layout_a`, or `layout_b`; must match the loaded world |

The endpoint in [.env.example](.env.example) is the team deployment example; replace it for your environment. `QWEN_TIMEOUT_SECONDS` is used by the standalone client, not the Agno model. `.env` and credentials stay local.

### 2. Prepare Webots and the ROS images

On a new machine, download/extract the official Windows Webots release and build the simulation base image before the native ROS image:

```powershell
.\scripts\setup-webots-windows.ps1
docker compose -f compose.simulation.yaml --progress plain build
docker compose -f compose.native.yaml --progress plain build
```

The base build downloads Webots and its official offline assets. The native image derives from `csci5551-simulation:humble-r2025a`; the Windows application is extracted under `.runtime/webots-R2025a/`. Existing installations only need relevant rebuilds when source or image inputs change.

### 3. Start the simulation

```powershell
.\scripts\native-stack.ps1 start complete_apartment on
.\scripts\native-stack.ps1 status
```

`on` keeps the main Webots view rendered; `off` disables that view while sensors keep running. A local Docker-exec relay forwards the controller byte stream using lossless compression. The ROS domain is `55`; the controller port is `1235`.

Use the native stack on this Windows setup. [compose.simulation.yaml](compose.simulation.yaml) retains the complete Linux simulator, with WSLg-specific device/socket mounts. Run one simulation stack at a time; the older WSL/Spark launchers are alternative paths.

### 4. Start the agent

```powershell
uv run --locked python -m agent.service
```

Open [http://127.0.0.1:7777/docs](http://127.0.0.1:7777/docs). Stop the foreground service with Ctrl+C. Background service and CLI commands:

```powershell
uv run --locked python -m agent.manage start
uv run --locked python -m agent.manage status
uv run --locked python -m agent.manage stop
uv run --locked python -m agent.cli "Introduce yourself."
```

Foreground and background instances share port `7777`; stop the background instance before starting a foreground service. `WinError 10048` means the port is occupied. `AGNO_HOST` and `AGNO_PORT` override the defaults.

With the [Agno AgentOS web UI](https://os.agno.com/), use endpoint `http://localhost:7777` and leave Token blank. If Chrome blocks loopback access, allow Local network access for that site in browser settings. The service allows the official web UI origin through CORS.

Example agent request:

> Use indoor-exploration. Query existing memory, explore nearby unobserved areas, then stop and report the evidence for a recognizable room.

Stop the simulation separately:

```powershell
.\scripts\native-stack.ps1 stop
```

## Single-agent application

[agent/definition.py](agent/definition.py) defines the single agent, ID `memorynavi`. It registers five robot tools plus `RoomMemoryTools()`. The [indoor-exploration skill](agent/skills/indoor-exploration/SKILL.md) is loaded through Agno `Skills` / `LocalSkills`. For matching tasks, the model reads its full instructions with `get_skill_instructions`. The skill contains no preset room coordinates or scoring answers.

The model uses native Agno `OpenAILike` with `request_params={"parallel_tool_calls": False}` and `stop=["</tool_call>"]`. The current OpenRouter Qwen route was observed returning multiple calls despite the parallel flag; the stop marker returns the first tool result before continuing. This depends on provider parsing and does not guarantee execution-level mutual exclusion across providers or concurrent runs. There is no custom model class, tool queue, or stream filter.

The definition adds no token limit, temperature, retry, timeout, or thinking setting. Native streaming and image returns remain enabled. Restart after changing the definition, tools, skill, or scene configuration; interrupted tasks do not resume automatically.

### Sessions and streaming

Submit form POST requests to `/agents/memorynavi/runs`. Reuse `session_id` to continue a conversation:

```powershell
curl.exe -N http://127.0.0.1:7777/agents/memorynavi/runs `
    -F "message=Hello" -F "stream=true" -F "session_id=local-chat"
```

The last four runs of text history are included in context and stored in `agent/.runtime/sessions.db`. Images are used for the current observation and are not stored in later history. Room memory is separate JSON read through the memory tool. Formal experiment policies have not been migrated into Agno.

`stream=True` and `stream_events=True` expose native run, model, tool, and content events through `RunCompleted`. Clients must consume the entire stream. Tools return results and media normally; intermediate content does not pause tasks for confirmation.

## Robot tools

| Tool | Implementation | Behavior |
|---|---|---|
| `get_observation(direction)` | [get_observation.py](agent/tools/get_observation.py) | RGB, actual pose, observation ID, and rotation result |
| `navigate_to(...)` | [navigate_to.py](agent/tools/navigate_to.py) | Local motion from live lidar or a global route to a known map point |
| `stop(enabled=False)` | [stop.py](agent/tools/stop.py) | Disables motor motion, cancels motion actions, returns stationary state |
| `pose_projection(x, y)` | [pose_projection.py](agent/tools/pose_projection.py) | Straight-line distance from the observed pose to a map point |
| `check_occupation()` | [check_occupation.py](agent/tools/check_occupation.py) | Eight lidar sectors and body-aware motion measurements |

[agent/ros_transport.py](agent/ros_transport.py) executes the ROS half of each tool in the selected container. `ROBOT_RUNTIME=wsl` selects the retained WSL path.

### Camera observations

```python
get_observation(direction="front")
get_observation(direction="left")
get_observation(direction="right")
get_observation(direction="doorway")
```

`front`, `left`, and `right` return one frame after requesting 0 degrees, +60 degrees, or -60 degrees relative to the current heading. Side views use Nav2 Spin. The response reports requested and actual rotation; an aborted spin still returns the current image and is not a completed side view.

`doorway` uses one initial heading: observe left +60 degrees, observe right -60 degrees, then request restoration. It returns two labeled frames and `heading_restored`. The camera is fixed to the chassis; choose a position with turning space before a narrow doorway. The tool does not insert automatic observation stops into long routes.

### Navigation and body geometry

```python
navigate_to(direction="front_right", distance=0.4)
navigate_to(direction="back", distance=0.3, linear=0.05)
# Use coordinates returned by memory or supplied for the actual scene:
navigate_to(x=6.6, y=2.2, linear=0.15, angular=0.4)
```

Relative directions are `front`, `front_left`, `left`, `back_left`, `back`, `back_right`, `right`, and `front_right`. Code computes coordinates from the actual pose; local steps are capped at 0.6 m. After any required Spin, fresh lidar clips travel to the measured whole-body sweep. Forward motion uses DriveOnHeading; `back` uses BackUp without turning around. Local speed uses the requested positive limit and configured braking estimate. `reverse=True` remains compatible; reverse coordinates supply a distance, and code recalculates the rear target.

Known map `x/y` uses global NavigateToPose with the static map as a route reference. The native development configuration derives a footprint-aware Smac Lattice planner from [configs/nav2.yaml](configs/nav2.yaml). [configs/navigate_body.xml](configs/navigate_body.xml) requests replanning each second. The local costmap uses live lidar plus inflation. Temporary speed settings and map-goal tolerances of 0.03 m / 0.05 rad are restored on exit. `arrived` requires native success and actual error within 0.03 m of the computed target; clipped travel does not mean the original distance was completed.

The native development footprint is approximately 35.3 x 25.1 cm, plus 1 cm padding. The 0.45 m inflation radius is a cost field. Nav2 collision prediction and Webots physical collisions remain active. The old tool-layer 15/30/22 cm stop/slow/release thresholds, continuous distance supervision, and automatic retreat are paused; [motion_execution.py](agent/tools/motion_execution.py) is retained but not called by current tools.

Responses include Nav2 status (`4` success, `5` canceled, `6` aborted), `arrived`, start/target/final pose, distance error, observation ID, and motion feedback. Map navigation retains a 120 s wait. Failures do not report arrival. `stop(False)` cancels NavigateToPose, BackUp, DriveOnHeading, and Spin and disables the motion switch; the next navigation re-enables it. `publish_velocity.py` only supports cleanup of legacy publishers and is not registered with the agent.

`check_occupation()` returns eight 45-degree sectors, raw nearest ranges, pose, `body_geometry`, and `navigation_options`. [body_geometry.py](agent/tools/body_geometry.py) computes turning sweeps, straight travel until first contact, and an ideal braking-speed estimate from the actual Nav2 footprint and scan. `open_directions` retains the raw range >=1 m meaning; it is not a movement whitelist. `feasible=null` / `collision_checked=false` means a complete route has not been checked. These measurements do not guarantee collision-free physical execution under occlusion, scan-height limits, or control error.

`pose_projection(x, y)` returns planar Euclidean distance in metres, not image projection, route length, or reachability. The project uses an identity `map -> odom` transform. Neither measurement tool moves the robot.

## Room memory

[RoomMemoryTools](agent/tools/room_memory.py) exposes only `query_room_memory`; add/update methods and registrations remain commented out.

```python
query_room_memory(kind="room")
query_room_memory(kind="room", query="kitchen")
query_room_memory(kind="room", record_id="kitchen")
query_room_memory(kind="object", query="refrigerator")
query_room_memory(kind="connection", room_id="kitchen")
```

Use stable IDs returned by the overview. Each call combines public `assets/maps/<layout>.geometry.json` with semantic JSON from `agent/.runtime/room_memory/<layout>.json`, or the scene's `CURRENT` snapshot when that file is absent. Records are joined by ID within the configured scene:

- Rooms contain `geometry` (bounds, navigation target, existing waypoints), `semantic` or null, objects, and adjacent connections.
- Connections combine existing geometric portals and semantic edges. Objects preserve recorded attributes/evidence and include room geometry.
- Navigation targets are selected from a 0.25 m grid by geometric clearance. They are robot standpoints, not object positions, guaranteed reachable goals, or task-specific routes.

Queries use case-insensitive substrings; all space-separated terms must match. There are no embeddings or automatic synonym expansion. Empty `query` lists the selected kind. Read memory again for a new room/subtask, revisit, or missing context; reuse results within a subtask. Every call reloads the files. An `observer_pose` is an observation location, not an object coordinate.

The current apartment has eight geometric regions and navigation targets, zero semantic records, and no recorded portals/waypoints. Missing records do not establish that an object or passage is absent. Confirm objects with the camera. Queries never create/modify files or import objects from world truth or scoring answers; discoveries stay in conversation history. Match `ROOM_MEMORY_LAYOUT` to the world and restart after changing it.

`agent/tools/room_memory.py` is host-only and excluded by `.dockerignore`. Copying it into `/project/agent/tools` would shadow the installed ROS `room_memory` package. ROS tools use the package under `/opt/room_memory/install`; Agno is not a ROS-container dependency.

## Standalone client and Spark deployment

The standalone client uses the same local `.env`:

```powershell
uv run --locked python -m clients.qwen_client --models
uv run --locked python -m clients.qwen_client --prompt "Describe the image." --image path/to/image.jpg
uv run --locked python -m clients.qwen_client --prompt "Hello" --stream
```

The Spark model configuration is [configs/qwen36_spark.json](configs/qwen36_spark.json), managed with `scripts/model_service.py start|status|stop`. Its deployment target is Qwen3.6-35B-A3B with 262,144-token context, one concurrent request, and a 4 GiB FP8 KV cache. This requires the configured Spark runtime, weights, and model image; it is separate from the Windows simulator. Flash remains stopped. [scripts/team_api.py](scripts/team_api.py) manages shared access with a separate key per collaborator.

## Formal ROS workflow and evaluation

The retained Spark/Linux entry point requires the local `memorynavi:humble-uv-20260812` base image and Webots Flatpak/X11. It uses container `csci5551-room-memory`. These commands target that setup, not the native Windows container:

```bash
python3 scripts/bootstrap.py
make up LAYOUT=layout_a
make status
make sensors
python3 scripts/project.py switch --layout layout_b
make stop
```

After Dockerfile changes, `python3 scripts/bootstrap.py --recreate` recreates that project's container. Switching layouts reuses the existing Webots process. Geometry-only checks on Layout A:

```bash
python3 scripts/inside.py ros2 run room_memory navigate pose
python3 scripts/inside.py ros2 run room_memory navigate reset 1 2 0
python3 scripts/inside.py ros2 run room_memory navigate goto 10 2 0 --timeout 90
python3 scripts/qualify.py --layout layout_a --tag my_check
```

The formal model loop uses the selected profile in [configs/models.json](configs/models.json), independent of Agno. Example pilot run on the configured Spark/Linux stack:

```bash
python3 scripts/inside.py python3 /project/evaluation/run_episode.py \
  --task layout_a_pilot_o02 --mode model --policy selective \
  --run-id my_selective_plant --budget 360
```

Use a new run ID for every attempt. Policies are `task_only`, `complete`, and `selective`; pilot tasks are separate from the formal set. The online task node never reads [evaluation/answers.json](evaluation/answers.json); only the independent evaluator uses it. Model-requested stopping alone does not establish success.

Runs retain model inputs, raw outputs/usage, images, navigation outcomes, source fingerprints, telemetry, and scoring under `results/`. Failures, cancellations, timeouts, and exhausted budgets remain in the record. Resource sampling currently measures whole-host used memory, not model-only GPU memory. The shared formal budget requires all 24 two-model/three-policy/four-task pilot records; the 120-run plan is not a completed experiment.

| Component | Main interfaces |
|---|---|
| `sim_bridge` | Clock, odometry, TF, RGB/depth, lidar; `/observe`, `/reset_episode`, `/set_motion_enabled` |
| Nav2 | `/navigate_to_pose`, `/spin`, `/drive_on_heading`, `/backup`; known geometry and ground-truth TF |
| `memory_server` | `/query_memory`, fixed-policy JSON views |
| `task_server` | `/run_navigation_task`, semantic decisions and constrained execution |
| Independent evaluator | Reads `/evaluation/telemetry` without feeding answers to the model |

Native Windows ROS inspection:

```powershell
docker compose -f compose.native.yaml exec -T ros sim-entrypoint.sh ros2 node list
docker compose -f compose.native.yaml exec -T ros sim-entrypoint.sh ros2 topic list -t
```

RGB is `/camera/image_raw`; depth is `/camera/depth`; lidar is `/scan`. Camera/lidar use BEST_EFFORT QoS; static maps and TF use RELIABLE/TRANSIENT_LOCAL. Idle navigation topics need not publish new messages. Windows Webots/relay logs are in `.runtime/native-docker/`; ROS logs are in container `/tmp/room-memory/`.

## Repository layout and local-only material

| Path | Contents |
|---|---|
| `agent/` | Agno definition, service, tools, exploration skill |
| `ros2_ws/src/` | ROS interfaces, simulation bridge, memory/task nodes, Nav2 launch |
| `assets/` | Webots worlds, public maps, evaluator scene annotations |
| `memory/` | Versioned room-memory snapshots |
| `evaluation/` | Tasks, independent answers/scoring, budget and run planning |
| `clients/`, `scripts/` | API client, deployment and simulation launchers |
| `configs/`, `docker/` | Model/navigation configuration and image definitions |
| `pyproject.toml`, `uv.lock` | Shared Python dependency configuration and lock |

See [structure.md](structure.md) for the existing detailed index. `docs/`, `test/`, `tests/`, and `results/` stay local and are excluded from Git and Docker build contexts. Local installations retaining the test suites can run `uv run python -m pytest agent/tests tests clients/tests -q`; a fresh clone does not include them. `make test` targets the retained Spark container and also requires local tests. No test result substitutes for physical navigation evidence.

`.env`, credentials, `.runtime/`, virtual environments, model weights, caches, and generated ROS build outputs are also excluded. Historical operational documents and raw evidence referenced by the progress/index files are local material. Development smoke runs from different executor/world/snapshot/profile versions are not pooled as formal comparison results.

# Selective Room Memory for Low-Cost Indoor Robot Navigation

**English** | [简体中文](README.zh-CN.md)

A CSCI5551 course project studying how a robot can select and use known room memories for indoor navigation. The main input is **JSON history memory plus the current RGB image**. Webots provides simulation and ground-truth localization; ROS 2 and Nav2 handle geometric execution.

The runtime target is **Linux**; Windows is used for development. Linux runs Webots and ROS 2 Humble/Nav2 with one Agno agent. The optional Windows development setup uses native Webots R2025a with NVIDIA rendering and Docker ROS/Nav2. Formal three-policy experiments use a separate ROS task server.

**Status:** development prototype. Recent tasks used the complete Linux simulation container. Both bedroom repeats remained blocked; the doorway repeat restored its heading but did not complete its side views. Full-apartment exploration has not passed acceptance. The two-model pilot, shared budget, and planned 120-run study remain unfinished. `complete_apartment` has no formal semantic-memory snapshot or scoring tasks. See [project intent](PROJECT_INTENT.md), [current architecture](structure.md), and [progress and evidence](PROGRESS.md).

## Start Here

The normal entry is `main.py`: task + instructions + skill + tools are assembled in Python, the agent executes the task, and the script prints `result.content` after completion. It does not open a chat window, start AgentOS, or wait for `input()`.

| How you want to run | Entry |
|---|---|
| Run a task from a terminal or another program | `uv run --locked python main.py "Your task"` |
| Run the task configured in Python | `uv run --locked python main.py` |
| Call from synchronous Python code | `from agent import run_task` |
| Call inside an async application | `from agent import arun_task` |
| Optional interactive terminal conversation | `uv run --locked python -m agent.cli` |
| Optional HTTP/web service | `agent.service` / `agent.manage`; not needed for the task launcher |

Read [Linux setup](#linux-setup) for dependencies and API configuration, then choose a robot stack:

| Robot stack | Where to continue |
|---|---|
| Complete Linux simulation container used in recent tasks | [Complete Linux Simulation](#complete-linux-simulation); the supplied Compose uses Windows/WSLg graphics mounts |
| Existing Spark/Linux host with Webots Flatpak | Step 3 of [Linux setup](#linux-setup) |
| Optional Windows native Webots renderer with Docker ROS | [Windows development](#quick-start-windows-development) |

Then read [launcher usage](#launcher-usage), [Python API](#python-api), [use cases](#use-cases), and [troubleshooting](#troubleshooting). Text-only and local-memory examples do not need a robot stack.

## Linux Setup

Run all commands from the repository root.

### 1. Prepare the Environment

The host needs Python >=3.10, [uv](https://docs.astral.sh/uv/), and a reachable Qwen-compatible API. Robot tasks also need a running Docker daemon, the project's ROS 2 Humble/Nav2 container, and connected Webots simulation.

`main.py` starts the agent for one task. It does **not** start the model server, Docker, Webots, or ROS. A pure text task needs only the model API; a Python task restricted to `RoomMemoryTools()` needs the API and local memory/maps, but no ROS. See the use cases below.

On a new checkout, install dependencies and create your local configuration once:

~~~bash
uv sync --locked
cp .env.example .env
~~~

For an existing checkout, keep your existing `.env` and run `uv sync --locked` after pulling dependency changes.

### 2. Configure the API and Scene

Edit `.env`. This example matches the Linux Layout A walkthrough below; replace the API address, key, and served model ID with your actual deployment:

~~~dotenv
QWEN_BASE_URL=http://127.0.0.1:8011/v1
QWEN_API_KEY=replace-with-your-personal-team-key
QWEN_MODEL=qwen3.6-35b-a3b
ROBOT_RUNTIME=docker
ROBOT_DOCKER_CONTAINER=csci5551-room-memory
ROBOT_DOCKER_ENTRYPOINT=/usr/local/bin/room-memory-entrypoint
ROOM_MEMORY_LAYOUT=layout_a
~~~

| Setting | Meaning |
|---|---|
| `QWEN_BASE_URL` | Reachable OpenAI-compatible model API, including `/v1` |
| `QWEN_API_KEY` | Key for that API |
| `QWEN_MODEL` | Model ID actually served by that API, not a local weight-directory name |
| `ROBOT_RUNTIME` | Use `docker` on a Linux host; use `local` when the agent is inside the simulation container |
| `ROBOT_DOCKER_CONTAINER` | Container that has this project's ROS tools |
| `ROBOT_DOCKER_ENTRYPOINT` | Entrypoint that loads the ROS/install environment in that container |
| `ROBOT_ROS_ENTRYPOINT` | ROS entrypoint for `local` mode; defaults to `/usr/local/bin/sim-entrypoint.sh` |
| `ROOM_MEMORY_LAYOUT` | Memory/map scene; must match the world actually loaded |
| `QWEN_TIMEOUT_SECONDS` | Optional standalone-client setting; it does not configure the Agno task runner |

The defaults differ by host/image:

| Stack | Container | Entrypoint |
|---|---|---|
| Linux project stack | `csci5551-room-memory` | `/usr/local/bin/room-memory-entrypoint` |
| Windows native-Webots development | `csci5551-native-ros-1` | `sim-entrypoint.sh` |
| Complete simulation Compose image | `csci5551-simulation-simulation-1` | `sim-entrypoint.sh` |

Explicit `.env` values override platform defaults. Update both container and entrypoint when moving a configuration from Windows to Linux. [.env.example](.env.example) defaults to `complete_apartment`; change it to `layout_a` for this walkthrough. Environment variables already set by the caller take precedence over `.env`.

The complete simulation image contains Webots, ROS, and ROS-side tool scripts; it does not install the full Agno application or its venv. Run the agent from this checkout and set the Docker container/entrypoint explicitly, or use the separately prepared container-local deployment described in [Complete Linux Simulation](#complete-linux-simulation).

Check API connectivity without a navigation task:

~~~bash
uv run --locked python -m clients.qwen_client --models
~~~

This lists models; use the actual served ID in `QWEN_MODEL`. It does not start the model service.

### 3. Start the Linux Robot Stack

For the complete container used in recent tasks, continue with [Complete Linux Simulation](#complete-linux-simulation). The commands in this step apply to the retained Spark/Flatpak stack only.

These commands target the existing Spark/Linux stack. Its first build requires the local `memorynavi:humble-uv-20260812` base image and Webots Flatpak (`com.cyberbotics.webots`) with X11 access. [docker/Dockerfile](docker/Dockerfile) uses that base; this is not a complete from-scratch installer for an arbitrary Linux machine.

If that environment is prepared but the project container/install is not built, run once:

~~~bash
python3 scripts/bootstrap.py
~~~

Then start Webots/bridge and Nav2:

~~~bash
python3 scripts/project.py start --layout layout_a
python3 scripts/project.py nav --layout layout_a
python3 scripts/project.py status
python3 scripts/inside.py ros2 node list
python3 scripts/inside.py ros2 lifecycle get /bt_navigator
~~~

The node list should include the bridge and Nav2 nodes; the navigator should report `active`. If this stack is already running for the correct world, reuse it.

This launcher's `--layout` accepts only `layout_a` and `layout_b`. For an already configured `complete_apartment` simulation, use its own launcher and set the matching container, entrypoint, and memory scene. [compose.simulation.yaml](compose.simulation.yaml) currently contains WSLg-specific mounts/devices and is not a generic native-Linux graphics configuration.

Use `start` + `nav` for this Agno workflow. `make up` / `project.py up` also launch the separate formal `task_server`. Run only one navigation workflow at a time.

### 4. Execute the First Task

~~~bash
uv run --locked python main.py "Query the room memory and summarize its known regions and semantic records. Do not navigate or turn."
~~~

The script loads the API configuration, adds the instructions, preloads the selected skill text, registers the tools, runs the task, and prints the final content. The default launcher exposes robot tools too; the memory-only Python example below limits the available project tools explicitly.

Output is collected until the task finishes. The current launcher is not a live progress stream, so silence while a model/tool request is in progress does not mean it is waiting for chat input.

### 5. Finish the Session

A completed script exits; Webots/ROS/model services keep running for the next task. After interrupting a robot task, invoke the existing stop tool while the bridge is still running, using the matching `.env`. This does not call the model:

~~~bash
uv run --locked python -c "import asyncio; from agent.tools.stop import stop; print(asyncio.run(stop()))"
~~~

The result should report `motion_enabled=false` with stationary measured velocity. The simulation services remain available.

To shut down the retained Spark/Flatpak stack after parking:

~~~bash
python3 scripts/project.py stop
~~~

The complete simulation container has its own shutdown command in the next section.

## Complete Linux Simulation

This route runs Webots R2025a, bridge, and ROS 2 Humble/Nav2 in `csci5551-simulation-simulation-1`. It does not start the model server, Agno, `memory_server`, or formal `task_server`. Reuse a running container when its world and configuration are already correct.

### 1. Build and Start

The supplied [compose.simulation.yaml](compose.simulation.yaml) uses Docker Desktop/WSLg mounts and `/dev/dxg` on the Windows development host. Its processes run on Linux; a native Linux host needs graphics/device mounts appropriate to that host before using this Compose file. For the supplied WSLg configuration:

~~~bash
docker compose -f compose.simulation.yaml --progress plain build
docker compose -f compose.simulation.yaml up -d --force-recreate
docker compose -f compose.simulation.yaml ps
~~~

The default scene is `complete_apartment`. Recreating the container restarts the world; skip these commands when continuing from the existing position. `docker restart` alone keeps the existing container image and does not deploy a new build.

### 2. Configure the Agent

Keep the API settings from the setup section, and use these robot settings in the checkout's `.env`:

~~~dotenv
ROBOT_RUNTIME=docker
ROBOT_DOCKER_CONTAINER=csci5551-simulation-simulation-1
ROBOT_DOCKER_ENTRYPOINT=/usr/local/bin/sim-entrypoint.sh
ROOM_MEMORY_LAYOUT=complete_apartment
~~~

Run `uv sync --locked` before the first task. The model API must be reachable from the agent's machine. Recent tasks used the existing OpenRouter `qwen/qwen3.6-35b-a3b` configuration, independently of the simulation image; use the ID actually served by your endpoint.

### 3. Confirm Nav2 and Its Parameters

~~~bash
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 lifecycle get /bt_navigator
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /local_costmap/local_costmap plugins
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /planner_server GridBased.plugin
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /behavior_server min_rotational_vel
~~~

Expected: navigator `active`, local plugins `obstacle_layer` and `inflation_layer`, planner `nav2_smac_planner/SmacPlannerLattice`, minimum rotation speed `0.04`. [docker/run-simulation.sh](docker/run-simulation.sh) generates `/tmp/room-memory/nav2_agent.yaml` and loads it through the source launch file's `nav2_params` argument. The base YAML alone does not establish which parameters the running nodes use.

`scripts/inside.py` is fixed to `csci5551-room-memory`; it does not inspect this complete-simulation container or follow `ROBOT_DOCKER_CONTAINER`.

### 4. Execute a Task and Stop

With the checkout's agent configured as above:

~~~bash
uv run --locked python main.py "Observe the front and read the lidar without navigating or turning, then stop and report the actual observations."
uv run --locked python -c "import asyncio; from agent.tools.stop import stop; print(asyncio.run(stop()))"
~~~

The second command stops directly without a model request. Confirm the connected scene with the first observation before running navigation examples.

An optional container-local deployment places the full agent checkout, `.env`, skills, maps/memory, and locked dependencies under `/opt/task-agent`, using `/opt/task-agent-venv`. ROS scripts remain under `/project/agent/tools/`, with no agent Toolkit `room_memory.py` there. If that separate deployment is already prepared, as in the recent repeats:

~~~bash
docker exec -w /opt/task-agent -e ROBOT_RUNTIME=local -e ROOM_MEMORY_LAYOUT=complete_apartment csci5551-simulation-simulation-1 /opt/task-agent-venv/bin/python main.py "Observe the front, stop, and report the actual image."
~~~

`local` uses `/usr/local/bin/sim-entrypoint.sh` and `/usr/bin/python3` for ROS subprocesses, without a Docker socket mount. Keep `.env` in the separate agent root and out of image builds. The simulation Dockerfile does not create `/opt/task-agent*` or install Agno there; recreating the container requires preparing that manual deployment again, or running the agent from the host checkout.

### 5. Logs and Shutdown

~~~bash
docker exec csci5551-simulation-simulation-1 tail -n 60 /tmp/room-memory/nav.log
docker compose -f compose.simulation.yaml stop
~~~

The first command reads Nav2 logs. The second stops the whole simulation and is only needed when ending the session. Webots/bridge logs are `/tmp/room-memory/webots.log` and `bridge.log`; a manually reloaded Nav2 process can use another log file. Ending `main.py` alone leaves the simulation running.

## Launcher Usage

### Set the Task in Code

[main.py](main.py) has three editable defaults:

~~~python
TASK = "Query the current scene's room memory and summarize known geometric regions and semantic records."
INSTRUCTIONS = ["Report the task result in Chinese, based on actual tool outputs."]
SKILL_NAMES = ["indoor-exploration"]
~~~

Its `run_task(..., tools=default_tools())` call supplies five robot functions and the read-only memory Toolkit. Change that call to provide another tool list, as shown in the Python examples.

~~~bash
# Execute TASK from main.py.
uv run --locked python main.py

# Override only the task text for this run.
uv run --locked python main.py "Observe the front and report what is actually visible."

# Continue stored text history with an explicit task.
uv run --locked python main.py --session-id inspection-01 "Summarize the previous observations."

# Inspect arguments without calling the model.
uv run --locked python main.py --help
~~~

Only task text and `--session-id` are CLI arguments. Instructions, skill selection, and tools are configured in Python. Omitting a task always executes `TASK`, including when `--session-id` is present.

If the project virtual environment is already activated, `python main.py "Your task"` is equivalent. The `uv run --locked` form selects the repository's locked environment automatically.

## Python API

### Complete Example

The following can be the body of a Python script in the repository root:

~~~python
from agent import run_task
from agent.definition import default_tools

result = run_task(
    "Query the room memory and summarize the available regions.",
    instructions=["Report actual tool results in Chinese."],
    skill_paths=["agent/skills"],
    skill_names=["indoor-exploration"],
    tools=default_tools(),
    session_id="inspection-01",
)
print(result.content)
print(result.session_id)
~~~

Run your script with `uv run --locked python your_script.py`. Execute from the repository root so the `agent` package and relative skill paths are available; the current project is not installed as a system-wide Python package.

| Argument | Default | Behavior |
|---|---|---|
| `task` | Required | User task passed to the model |
| `instructions` | `None` | A string or list of strings appended to the base identity prompt |
| `skill_paths` | Project `agent/skills` directory | List of directories loaded by native `LocalSkills`; relative paths use the working directory |
| `skill_names` | `("indoor-exploration",)` | Names whose full instructions are injected before the first model request |
| `tools` | `None` | Use project defaults; an explicit list replaces the project's tools |
| `session_id` | `None` | New session when omitted; reuse an ID to load its stored text history |

Skill names must match the `name` field of a loaded `SKILL.md`. `skill_names=[]` disables preloading full bodies but leaves native discovery/access available for loaded skills. `skill_paths=[]` loads no skills; pair it with `skill_names=[]`. Likewise, `tools=[]` removes project tools, but skill-access tools still exist when skills are loaded. Use all three empty lists for a text-only agent.

`run_task()` waits for completion and returns native Agno `RunOutput`; `content` is the model's result, `session_id` identifies its history, and `run_id` identifies the run. Each call creates one agent and closes its model HTTP client afterward. Robot tools remain async internally.

### Async Applications

Use `arun_task()` when your program already has an event loop:

~~~python
import asyncio
from agent import arun_task

async def main():
    result = await arun_task(
        "Query existing room memory.",
        session_id="inspection-01",
    )
    print(result.content)

if __name__ == "__main__":
    asyncio.run(main())
~~~

In an existing async function, use `await arun_task(...)` directly. `run_task()` uses `asyncio.run()` internally and is intended for synchronous callers.

### Launch from Another Program

A scheduler, GPT tool, or another program can invoke the same task script:

~~~python
import subprocess
from pathlib import Path

project = Path("/path/to/CSCI5551_MemoryNavi")
subprocess.run(
    ["uv", "run", "--locked", "python", "main.py",
     "Query the room memory and summarize known regions."],
    cwd=project,
    check=True,
)
~~~

Replace `project` with the real checkout. This uses its `.env` and prints results in the invoking terminal; use the Python API when the caller needs the `RunOutput` object rather than console output.

## Use Cases

These are task and integration examples, not newly measured navigation results.

### A. Test the Model Without ROS

Only the model API and Python dependencies are needed:

~~~python
from agent import run_task

result = run_task(
    "Reply with one short sentence in Chinese.",
    skill_paths=[],
    skill_names=[],
    tools=[],
)
print(result.content)
~~~

### B. Query Local Memory Without Robot Tools

The model can read memory, but no project robot function is registered:

~~~python
from agent import run_task
from agent.tools.room_memory import RoomMemoryTools

result = run_task(
    "List the current scene's rooms and navigation targets from memory. Distinguish geometry from semantic records.",
    skill_paths=[],
    skill_names=[],
    tools=[RoomMemoryTools()],
)
print(result.content)
~~~

Set the correct `ROOM_MEMORY_LAYOUT` first. This needs the model API and local maps/memory; it does not need Webots or ROS. Empty semantic records do not mean the scene has no known geometry.

### C. Observe or Navigate in the Running Simulation

The model API, Webots, bridge, and Nav2 must be ready.

~~~bash
# Front observation stops previous motion before obtaining an image.
uv run --locked python main.py "Observe the front and read the lidar. Report the current state without navigating or turning."

# This task can move the robot.
uv run --locked python main.py "Query known rooms, select an existing navigation target, navigate to it, then observe the front, stop, and report the actual result."
~~~

The selected exploration skill is already injected; the task does not need to say “load the skill.” Use coordinates returned for the actual scene, not guessed coordinates. Model completion text is not independent proof of physical arrival or formal experiment success.

### D. Inject Your Own Tool

Tools can be ordinary typed Python functions, async functions, or Agno Toolkits:

~~~python
from agent import run_task

async def read_inspection_label() -> dict:
    """Return the label for this scripted inspection."""
    return {"label": "inspection-01", "source": "script"}

result = run_task(
    "Read the inspection label with the supplied tool and report it.",
    instructions=["Use the actual tool result."],
    skill_paths=[],
    skill_names=[],
    tools=[read_inspection_label],
)
print(result.content)
~~~

For a robot task that also needs an extra tool, use `tools=[*default_tools(), read_inspection_label]` after importing `default_tools` from `agent.definition`.

### E. Add or Select a Skill

The built-in skill is [agent/skills/indoor-exploration/SKILL.md](agent/skills/indoor-exploration/SKILL.md). To add your own, create `my_skills/inspection-report/SKILL.md` with this structure:

~~~markdown
---
name: inspection-report
description: Summarize the evidence returned by an inspection task.
---

# Inspection Report

State what was observed, which tool produced the evidence, and what remains unknown.
~~~

Then load it by path and matching name:

~~~python
from agent import run_task

result = run_task(
    "Prepare a concise inspection report from the current room memory.",
    skill_paths=["agent/skills", "my_skills"],
    skill_names=["indoor-exploration", "inspection-report"],
)
print(result.content)
~~~

Create that file before running this example. The specified skill bodies are included before inference; they do not run Python functions by themselves. The model chooses from the registered tools while executing the task.

### F. Find a Bed or Observe Both Sides

For the running `complete_apartment` world, these independent task invocations use the skill already selected by `main.py`:

~~~bash
uv run --locked python main.py "Go to bedroom room_1, find the bed, approach to within 0.75 m, confirm it with the current camera, stop, and report whether the task was completed."
uv run --locked python main.py "Go to bedroom room_2, find the bed, approach to within 0.75 m, confirm it with the current camera, stop, and report whether the task was completed."
uv run --locked python main.py "Stay in place and use doorway observation once to view both sides and restore the starting heading. Do not translate. Stop and report any failed rotation honestly."
~~~

Run one command at a time. Each starts a new session from the robot's actual position; neither the launcher nor a new session resets the world. Bed distance needs a fresh RGB frame and a box on the actual bed surface. Doorway completion needs both side `rotation.completed` values and `heading_restored` to be true. Restored heading alone is insufficient, as demonstrated by the recent blocked-position repeat.

## Sessions, Results, and Troubleshooting

### Reuse a Session

~~~bash
uv run --locked python main.py --session-id inspection-01 "Query the room memory."
uv run --locked python main.py --session-id inspection-01 "Summarize the previous query without moving."
~~~

Text history is stored in `agent/.runtime/sessions.db`, with the last four runs included in context. Images serve the current observation and are not saved into later history. Room memory is separate JSON; new discoveries do not automatically write to it. Omit the ID or use a new ID for an independent task. Reusing an ID resumes context, not an interrupted physical action.

### Interpret the Result

`RunOutput.content` is the agent's report. A normal process exit or `task_finished=true` means the run ended, not that the robot met every requirement. Inspect actual tool results when your caller needs evidence:

~~~python
# After obtaining result from run_task(...) or await arun_task(...):
print(result.content)
for call in result.tools or []:
    print(call.tool_name, call.result)
~~~

| Task | Evidence to inspect |
|---|---|
| Reach a navigation point | Native action status, `arrived`, actual final pose and target error |
| Find an object within 0.75 m | Correct object in fresh RGB, correctly selected surface measurement, final stationary stop |
| Doorway observation | Both side rotations completed, heading restored, no translation |

An aborted action can return an image or partial motion. The final report can also contradict its tool results; keep the original and record unmet requirements. These development checks do not replace formal independent instance-boundary scoring. The launcher does not automatically create a `results/` experiment directory; save the returned run and independent telemetry through your calling script when needed.

### Troubleshooting

| Symptom | What to check |
|---|---|
| `KeyError: QWEN_...` | Create `.env` in the repository root and fill all three model settings |
| Connection failure / 401 / unknown model | Check the endpoint, key, and the actual served model ID with the standalone client |
| Docker connection failure | Start the Docker daemon for tasks using robot tools |
| Container or entrypoint not found | Match both `ROBOT_DOCKER_CONTAINER` and `ROBOT_DOCKER_ENTRYPOINT` to the stack above |
| `ModuleNotFoundError: agno` from ROS-side `room_memory.py` | The host-only Toolkit is shadowing the installed ROS package; keep it out of the ROS tool-script directory instead of installing Agno in ROS |
| Memory is empty or for the wrong scene | Match `ROOM_MEMORY_LAYOUT` to the loaded world; inspect geometry vs semantic counts |
| Custom skill cannot be loaded | Create its `SKILL.md`, check the directory, and match `skill_names` to its frontmatter name |
| `asyncio.run() cannot be called from a running event loop` | Use `await arun_task(...)` in that application |
| No terminal output while running | This entry prints the final result after the run; it is not an interactive prompt |
| Tool waits or ROS operation times out | Check bridge observations and active Nav2 state; Agent map navigation allows 120 simulation seconds; service calls still use wall time |
| Spin aborts with `Collision Ahead - Exiting Spin` | Inspect current lidar/local costmap and actual rotation; confirm loaded plugins and Spin parameters with the commands above. Correct parameters do not make every narrow pose turnable |
| Rebuilding appears to have no effect | Deploy the built image by recreating the container when ready to restart the world; restarting an old container keeps its original image |
| Report says completed but side views failed | Inspect both `rotation.completed` results and `heading_restored`; `task_finished` is not a success flag |

Spark launcher logs are in `.runtime/`; complete-simulation ROS logs are in container `/tmp/room-memory/`; sessions are in `agent/.runtime/`. Use `RunOutput` fields when collecting results programmatically; console logs are not a stable JSON protocol. The runner adds no custom retries, task budget, or independent success evaluator.

### Implementation Notes

[agent/definition.py](agent/definition.py) builds the native Agno Agent; [agent/runner.py](agent/runner.py) provides sync/async task APIs. Native `OpenAILike` uses `request_params={"parallel_tool_calls": False}` and `stop=["</tool_call>"]`. The observed provider has returned multiple calls despite the parallel flag; the stop behavior depends on provider parsing and is not execution-level mutual exclusion. No custom model subclass or tool queue is used.

The task API returns the complete result with `stream=False`; tool calls and image handling still happen inside the run. Optional `agent.cli` retains native streaming. AgentOS is not required for either task API.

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

Windows uses SQLAlchemy's official pure Python wheels to avoid application-control blocks on its optional `.pyd` extensions. After pulling this dependency fix into an existing installation, run `uv sync --locked` again.

On first setup, edit your local `.env`:

| Variable | Purpose |
|---|---|
| `QWEN_BASE_URL` | Your OpenAI-compatible endpoint, including `/v1` |
| `QWEN_API_KEY` | Your personal API key |
| `QWEN_MODEL` | Model ID actually served by that endpoint |
| `ROBOT_RUNTIME` | `docker` for the current Windows stack |
| `ROBOT_DOCKER_CONTAINER` | Optional override; Windows default: `csci5551-native-ros-1` |
| `ROBOT_DOCKER_ENTRYPOINT` | Optional override; Windows default: `sim-entrypoint.sh` |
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

This is the optional native-renderer development route. Recent tasks used the [complete Linux simulation](#complete-linux-simulation) instead. Run one simulation stack at a time; the older WSL/Spark launchers are alternative paths.

### 4. Start the agent

```powershell
uv run --locked python main.py
```

The script runs the task defined in Python and prints its final result. Override that task or continue a stored session:

```powershell
uv run --locked python main.py "Introduce yourself."
uv run --locked python main.py --session-id task-session "Query the known room memory."
```

The launcher does not start an HTTP service or require AgentOS. Interactive terminal chat remains optional through `uv run --locked python -m agent.cli`; `agent.service` / `agent.manage` remain optional web entries.

Example agent request:

> Use indoor-exploration. Query existing memory, explore nearby unobserved areas, then stop and report the evidence for a recognizable room.

Stop the simulation separately:

```powershell
.\scripts\native-stack.ps1 stop
```

## Robot tools

| Tool | Implementation | Behavior |
|---|---|---|
| `get_observation(direction)` | [get_observation.py](agent/tools/get_observation.py) | RGB, actual pose, observation ID, and rotation result |
| `navigate_to(...)` | [navigate_to.py](agent/tools/navigate_to.py) | Local motion from live lidar or a global route to a known map point |
| `stop(enabled=False,finish=False,report="")` | [stop.py](agent/tools/stop.py) | Stops motors and actions; finish=True ends the entire Agno task after stopping |
| `pose_projection(x,y)` / `pose_projection(observation_id=...,bbox=...)` | [pose_projection.py](agent/tools/pose_projection.py) | Map-point distance, or same-frame RGB-D surface distance and computed approach point |
| `check_occupation()` | [check_occupation.py](agent/tools/check_occupation.py) | Eight lidar sectors and body-aware motion measurements |

[agent/ros_transport.py](agent/ros_transport.py) executes the ROS half of each tool in the selected container. `ROBOT_RUNTIME=wsl` selects the retained WSL path.

The tool-call snippets below show arguments the model can supply; they are not standalone scripts. These robot functions are async, so direct Python invocation requires their imports and `await`. Use the complete `run_task()` examples above for agent tasks.

### Camera observations

```python
get_observation(direction="front")
get_observation(direction="left")
get_observation(direction="right")
get_observation(direction="doorway")
```

`front`, `left`, and `right` return one frame after requesting 0 degrees, +60 degrees, or -60 degrees relative to the current heading. Side views use Nav2 Spin. The response reports requested and actual rotation; an aborted spin still returns the current image and is not a completed side view.

`doorway` uses one initial heading: observe left +60 degrees, observe right -60 degrees, then request restoration. It returns two labeled frames with `rotation.completed`, plus `heading_restored`; all three must be true for full completion. The right action's delta uses the actual left-end heading. The camera is fixed to the chassis; choose a position with turning space before a narrow doorway. The tool does not insert automatic observation stops into long routes.

### Navigation and body geometry

```python
navigate_to(direction="front_right", distance=0.4)
navigate_to(direction="back", distance=0.3, linear=0.05)
# Use coordinates returned by memory or supplied for the actual scene:
navigate_to(x=6.6, y=2.2, linear=0.15, angular=0.4)
```

Relative directions are `front`, `front_left`, `left`, `back_left`, `back`, `back_right`, `right`, and `front_right`. Code computes coordinates from the actual pose; local steps are capped at 0.6 m. After any required Spin, fresh lidar clips travel to the measured whole-body sweep. Forward motion uses DriveOnHeading; `back` uses BackUp without turning around. Local speed uses the requested positive limit and configured braking estimate. `reverse=True` remains compatible; reverse coordinates supply a distance, and code recalculates the rear target.

Known map `x/y` uses global NavigateToPose with the static map as a route reference. The shared Linux/native development configuration derives a footprint-aware Smac Lattice planner from [configs/nav2.yaml](configs/nav2.yaml). [configs/navigate_body.xml](configs/navigate_body.xml) requests replanning each second. The local costmap uses live lidar plus inflation. Path tracking and native behaviors share `cmd_vel_nav -> velocity_smoother -> cmd_vel`. Temporary speed settings and map-goal tolerances of 0.03 m / 0.05 rad are restored on exit. `arrived` requires native success and actual error within 0.03 m of the computed target; clipped travel does not mean the original distance was completed.

The native development footprint is approximately 35.3 x 25.1 cm, plus 1 cm padding. The 0.45 m inflation radius is a cost field. Nav2 collision prediction and Webots physical collisions remain active. The old tool-layer 15/30/22 cm stop/slow/release thresholds, continuous distance supervision, and automatic retreat are paused; [motion_execution.py](agent/tools/motion_execution.py) is retained but not called by current tools.

Responses include Nav2 status (`4` success, `5` canceled, `6` aborted), `arrived`, start/target/final pose, distance error, observation ID, and motion feedback. Agent map navigation allows 120 simulation seconds; Spin, forward and reverse action waits also use simulation time. Service calls retain wall time, as does the formal task_server's default budget. `main.py` has no intrinsic 600-second limit; account for measured simulation speed when imposing an external wall deadline. Failures do not report arrival. `stop(False)` stops motion without ending the task. Use `stop(finish=True,report="Actual outcome")` for the final stop: a native Agno post_hook ends the run and returns the stop state and report. `publish_velocity.py` only supports legacy process cleanup.

`check_occupation()` returns eight 45-degree sectors, raw nearest ranges, pose, `body_geometry`, and `navigation_options`. [body_geometry.py](agent/tools/body_geometry.py) computes turning sweeps, straight travel until first contact, and an ideal braking-speed estimate from the actual Nav2 footprint and scan. `open_directions` retains the raw range >=1 m meaning; it is not a movement whitelist. `feasible=null` / `collision_checked=false` means a complete route has not been checked. These measurements do not guarantee collision-free physical execution under occlusion, scan-height limits, or control error.

`pose_projection(x, y)` returns planar Euclidean distance in metres, not image projection, route length, or reachability. The project uses an identity `map -> odom` transform. Neither measurement tool moves the robot.

Object tasks use the same tool's RGB-D mode. This async parameter example assumes a box selected in the actual image, normalized to 0..1000:

```python
measurement = await pose_projection(
    observation_id=actual_camera_frame_id, bbox=[400, 250, 700, 800], standoff=0.60,
)
# Approach only when outside the requested distance; then reobserve and remeasure.
import json
data = json.loads(measurement.content)
await navigate_to(**data["approach_target"])
```

Camera calls retain aligned RGB/depth, intrinsics and pose in the ROS runtime's temporary `room-memory/observations/<frame_id>.npz`, outside semantic memory. RGB-D mode returns a ToolResult with JSON content, the original image marked with the box, and a selected-region crop. `distance_m` measures horizontal robot-center distance to that selected visible surface; `approach_target` is computed along the observation ray and still requires Nav2 execution. Keep the box's central region on the object; a wall crop measures a wall. This is not a ground-truth object-boundary score or independent instance evaluation. Room waypoint distance, nearest lidar return and RGB appearance are not substitutes. Remeasure a new frame after moving.

The complete Linux simulation image generates the shared Agent configuration: rectangular wheel footprint, Smac Lattice, live-lidar local map, low-speed Spin completion and native DriveOnHeading/BackUp braking. It explicitly loads the source launch with `nav2_params`, avoiding an outdated installed launch that ignored the derived file. No manual footprint update is needed on each start. Base `configs/nav2.yaml` and formal policy defaults stay separate. Build and recreate to deploy image-source changes; manually updating a running container does not update its image.

## Room memory

[RoomMemoryTools](agent/tools/room_memory.py) exposes only `query_room_memory`; add/update methods and registrations remain commented out.

The following are Toolkit method-call shapes; the complete memory-only Python script, including imports, is in Use Case B above.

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

The Agno Toolkit reads JSON files directly, without calling the formal `/query_memory` ROS service. `agent/tools/room_memory.py` belongs to the agent application and is excluded from ROS images by `.dockerignore`. Exposing it beside ROS tool scripts shadows the installed ROS `room_memory` package. `.dockerignore` applies to builds, not bind mounts; whole-repository mounts also need this agent/ROS script separation. The Linux project stack installs ROS under `/project/ros2_ws/install`; simulation/native-ROS images use `/opt/room_memory/install`. ROS-side scripts do not need Agno; an optional container-local agent uses its own venv and source directory.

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
| `main.py` | Python task launcher with code-defined instructions, skills, tools, and task |
| `agent/` | Agno definition, service, tools, exploration skill |
| `agent/runner.py`, `agent/definition.py` | `run_task` / `arun_task` API and on-demand single-agent construction |
| `ros2_ws/src/` | ROS interfaces, simulation bridge, memory/task nodes, Nav2 launch |
| `assets/` | Webots worlds, public maps, evaluator scene annotations |
| `memory/` | Versioned room-memory snapshots |
| `evaluation/` | Tasks, independent answers/scoring, budget and run planning |
| `clients/`, `scripts/` | API client, deployment and simulation launchers |
| `configs/`, `docker/` | Model/navigation configuration and image definitions |
| `compose.simulation.yaml`, `compose.native.yaml` | Complete Linux simulation on the WSLg host, or optional native Windows rendering |
| `pyproject.toml`, `uv.lock` | Shared Python dependency configuration and lock |

See [structure.md](structure.md) for the existing detailed index. `docs/`, `test/`, `tests/`, and `results/` stay local and are excluded from Git and Docker build contexts. Local installations retaining the test suites can run `uv run python -m pytest agent/tests tests clients/tests -q`; a fresh clone does not include them. `make test` targets the retained Spark container and also requires local tests. No test result substitutes for physical navigation evidence.

`.env`, credentials, `.runtime/`, virtual environments, model weights, caches, and generated ROS build outputs are also excluded. Historical operational documents and raw evidence referenced by the progress/index files are local material. Development smoke runs from different executor/world/snapshot/profile versions are not pooled as formal comparison results.

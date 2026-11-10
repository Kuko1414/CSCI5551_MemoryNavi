# Selective Room Memory for Low-Cost Indoor Robot Navigation

A CSCI5551 course project studying whether selective room-level semantic memory can reduce inference cost during indoor robot navigation. See [PROJECT_INTENT.md](PROJECT_INTENT.md) for the research scope and [PROGRESS.md](PROGRESS.md) for implementation status and evidence.

Repository: [Kuko1414/CSCI5551_MemoryNavi](https://github.com/Kuko1414/CSCI5551_MemoryNavi), private, default branch `main`.

| Responsibility | Deliverables |
|---|---|
| ROS infrastructure | [ROS implementation plan](docs/plans/ROS2_SIM_PLAN.md): compressed observations and capture geometry, relative-motion control, normal/emergency stopping, and all-around artificial potential field (APF) avoidance |
| Teammate: MCP and AI | [MCP/AI integration plan](docs/plans/MCP_AI_PLAN.md): `start_task`, prompts, skills, tools, observation sweeps, image-point projection, free-space analysis, and task state |

The default scene is the **official Webots R2025a `complete_apartment`**, with its rooms, furniture, and doorway geometry preserved. The original world is retained in `assets/worlds/upstream/`. The runnable version adds the project robot, wheel contact settings, a deterministic random seed, and resource URL resolution. The simplified `layout_a` and `layout_b` scenes remain available for historical development and regression checks.

The ROS stack runs independently of the teammate's AI loop. Topic names, message fields, and image encodings are defined in the [shared interface contract](docs/plans/INTERFACE_CONTRACT.md). The earlier `/agent/*` task-service design was superseded and was never implemented.

This is a development prototype. The official apartment has passed basic sensor, motion, and APF/stop checks; its semantic memory, scoring tasks, and cross-door navigation still need integration. Historical model-navigation results belong to the simplified scenes. Formal model profiles, the shared inference budget, and the proposed 120-run experiment remain unfrozen. Results and retained failures are indexed by scene in [VALIDATION.md](docs/VALIDATION.md).

## Runtime setup

Webots R2025a runs on the host. A dedicated Ubuntu 22.04 / ROS 2 Humble container runs the robot controllers, Nav2, and ROS-side scripts. Defaults are `ROS_DOMAIN_ID=55` and Webots external-controller port `1235`.

On the official scene, `sim_bridge` exports a 0.05 m occupancy grid from the expanded collision geometry before Nav2 starts. The previous MemoryNavi working tree and container are not runtime import dependencies.

The current Spark installation already has the `memorynavi:humble-uv-20260812` base image and Webots Flatpak. Initial setup on this environment:

```bash
python3 scripts/bootstrap.py
```

After changing the Dockerfile, recreate the project container:

```bash
python3 scripts/bootstrap.py --recreate
```

`--recreate` operates on the `csci5551-room-memory` container mounted to this workspace. The base image is a local prerequisite: another machine must provide it or separately qualify a compatible base. Bootstrap is not a complete installation procedure for an arbitrary host.

If the project is already running, check `make status` before repeating bootstrap or startup. Resource limits and recovery notes are documented in [OPERATIONS.md](docs/OPERATIONS.md).

## Start the robot stack

```bash
make robot-up
make status
make sensors
```

The default is `complete_apartment`. Both `make robot-up` and `make up` start only the ROS infrastructure for this scene; they do not launch the legacy semantic-memory task nodes.

Reuse the existing Webots process when switching scenes to avoid allocating another OpenGL context while the model is resident:

```bash
python3 scripts/project.py switch --layout complete_apartment --robot-only
```

Webots uses the current X11 session, with `DISPLAY=:0` by default. The main 3D view starts minimized with rendering disabled, while camera sensors continue rendering. Runtime logs are stored in `.runtime/`. `make stop` stops the project's recorded Webots process group and dedicated ROS container.

## Observations and relative motion

Read and decode a matching compressed RGB/depth sample, or inspect the robot state:

```bash
python3 scripts/inside.py python3 /project/scripts/read_rgbd.py
python3 scripts/inside.py ros2 topic echo /robot/state --once
```

Compressed RGB and depth retain their original **640 x 480** pixel dimensions. RGB uses JPEG quality 85. Depth is a directly decodable 16-bit PNG in millimetres, with zero indicating invalid depth; it does not use the `compressedDepth` packet format. Original floating-point depth remains available. `/camera/frame_info` associates each sample with its timestamp, camera intrinsics, and capture-time transform.

Relative goals use **metres and degrees**, not velocities. A combined command first determines the relative heading, then places the target at the requested distance in that direction. Setting `distance_m=0` requests an in-place turn:

```bash
python3 scripts/inside.py ros2 topic pub --once /robot/relative_goal \
  room_memory_interfaces/msg/RelativeGoal "{command_id: demo_turn, distance_m: 0.0, yaw_deg: 60.0}"
python3 scripts/inside.py ros2 service call /robot/stop std_srvs/srv/SetBool "{data: false}"
```

`/robot/stop` with `data: false` cancels normal motion while leaving autonomous APF avoidance active. With `data: true`, it latches an emergency stop that also stops APF motion. Explicitly calling `/set_motion_enabled` with `data: true` clears that latch, but a new motion request is still required. Clients should use `motion_allowed` in `/safety/state` and command completion states in `/robot/state` when coordinating actions.

## Official apartment checks

```bash
python3 scripts/inside.py python3 /project/scripts/check_apartment.py \
  --output /project/results/complete_apartment/my_apartment_check
```

Use a new output directory for every attempt. This check exercises sensors, relative motion, APF, and emergency stopping near real furniture in the official scene, without injecting extra obstacles. Doors retain their official default state. Cross-door tasks, semantic memory, and formal scoring require further integration; simplified-scene results do not count as official-apartment results.

## Shared Qwen service

The default `qwen36_35b` profile uses `http://127.0.0.1:8011/v1`. Start the Spark-optimized NVFP4 service with `make model-start`: 256K context, one concurrent request, and a fixed 4 GiB FP8 KV cache. Deployment and validation are described in [QWEN36_SPARK_DEPLOYMENT.md](docs/QWEN36_SPARK_DEPLOYMENT.md). Flash remains stopped.

The model allowlist is limited to `Qwen/Qwen3.6-35B-A3B`, `Qwen/Qwen3.8-27B`, and `Qwen/Qwen3.8-Flash-Next`. Runtime clients check the configured base-model allowlist and served identity marker. The complete pilot is pending, and all profiles remain `formal_ready=false`. Available local checkpoints are listed in [MODEL_INVENTORY.md](docs/MODEL_INVENTORY.md).

The teammate connects through the GL.iNet Tailscale subnet route to `http://192.168.8.140:8012/v1`, using an individual API key. Clients and CPU-side experiments use the workspace `.venv`. Start with [clients/README.md](clients/README.md); service administration and credential handoff are covered in [TEAM_API.md](docs/TEAM_API.md).

The November 2026 service checks verified local inference and the LAN endpoint from Spark itself. Those checks do not establish connectivity from the teammate's device. Current recorded service and robot-stack status is maintained in [PROGRESS.md](PROGRESS.md).

## Historical simplified-scene navigation

The following coordinate examples apply **only to an explicitly loaded Layout A**:

```bash
python3 scripts/inside.py ros2 run room_memory navigate pose
python3 scripts/inside.py ros2 run room_memory navigate reset 1 2 0
python3 scripts/inside.py ros2 run room_memory navigate goto 10 2 0 --timeout 90
python3 scripts/qualify.py --layout layout_a --tag my_check
```

The official apartment starts at `[-8.5, -4.5, 0]`; use its relative-goal interface for initial motion checks. `qualify.py` runs physical navigation to five fixed targets in a historical layout and preserves both successes and failures. These are executor qualification checks, not model experiments.

The legacy model loop combines Webots, ROS 2/Nav2, JSON memory, a local VLM, physical navigation, and independent scoring. After explicitly loading the matching simplified scene and starting its legacy task nodes, a model run can be submitted with:

```bash
python3 scripts/inside.py python3 /project/evaluation/run_episode.py \
  --task layout_a_pilot_o02 --mode model --policy selective \
  --run-id my_selective_plant --budget 360
```

Policies are `task_only`, `complete`, and `selective`. Use a new run ID each time to preserve evidence. The other Layout A pilot is `layout_a_pilot_o03`; Layout B uses `layout_b_pilot_o02` and `layout_b_pilot_o03`. Fixed tasks are stored in `evaluation/tasks.json`. Answers in `evaluation/answers.json` are reserved for the independent evaluator and are never read by the online task node.

A run produces:

- `results/runs/<run_id>/`: model inputs, raw responses and usage, images, navigation results, terminal state, and source fingerprints.
- `results/evaluation/<run_id>/`: independent simulator telemetry, scores, and system-memory samples.
- `results/qualification/`: geometric qualification summaries.

The model's `stopped` state means it requested a stop; success is determined independently by the evaluator. Failures, cancellations, and timeouts are retained. Memory samples cover the whole host's unified memory, including other processes, and are not model-specific peak GPU-memory measurements.

## Nodes and interfaces

| Node | Main interfaces |
|---|---|
| `sim_bridge` | `/clock`, `/odom`, TF, `/scan_raw`, `/scan`, raw/compressed RGB-D, `/camera/frame_info`; `/observe`, `/reset_episode`, `/load_world` |
| Nav2 | `/navigate_to_pose`; known occupancy map and ground-truth TF, without AMCL/SLAM |
| `relative_motion_controller` | `/robot/relative_goal`, `/robot/state`; relative targets and execution feedback |
| `apf_controller` | Sole publisher of final `/cmd_vel`; `/robot/stop`, `/safety/state`, `/set_motion_enabled`, and motion admission |
| `memory_server` | `/query_memory`; policy-specific JSON views for the legacy prototype |
| `task_server` | `/run_navigation_task`; legacy language-navigation entry point |
| Independent evaluator | Reads `/evaluation/telemetry`; does not expose answers to the model |

See [RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md) for execution and evaluation rules and [structure.md](structure.md) for the file layout and full ROS graph.

Inspect topics through the container entry point so the commands inherit ROS domain 55:

```bash
python3 scripts/inside.py ros2 topic list
python3 scripts/inside.py ros2 topic echo /camera/image_raw --qos-reliability best_effort --once --field width
```

Camera and laser topics use BEST_EFFORT QoS. The map and static TF use RELIABLE plus TRANSIENT_LOCAL; late subscribers need matching durability to receive stored data. An idle planner may publish no new path. The APF controller continues publishing the final velocity, including zero while idle.

## Tests and reproducibility

```bash
make test
```

Tests cover memory-policy boundaries, room retrieval, snapshot persistence, depth projection, geometric reachability, scan filtering, scoring, budgets, the model allowlist, APF behavior, image encoding, and preservation of the official environment. Physical checks and model smoke runs are reported separately in [VALIDATION.md](docs/VALIDATION.md).

Before comparing runs, record the world hash, source fingerprints, memory snapshot, and model profile. Smoke results from different development versions cannot be combined into a formal strategy comparison. Deferred report-format work, reference corrections, and additional baselines are described in [IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md).

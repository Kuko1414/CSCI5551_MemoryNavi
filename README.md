# Selective Room Memory for Indoor Robot Navigation

A CSCI5551 robot navigation experiment on NVIDIA Spark. A local Qwen model chooses what to observe or approach in a furnished Webots apartment. The agent can see no prior semantic memory (`task_only`), all room records (`complete`), or retrieved rooms and their connections (`selective`). All three policies use the same live RGB, depth projection, geometric map and Nav2 executor. [Project proposal](CSCI_5551_RoomMemory_Proposal.pdf) · [Progress](PROGRESS.md) · [中文说明](README.zh-CN.md)

## Set up the Spark checkout

The tested setup uses Python 3.12 and uv on the host, Webots R2025a from Flatpak, an ARM64 ROS 2 Humble container and a separate Qwen3.6-35B-A3B NVFP4 service. Run commands from the repository root on the Spark host.

```bash
make venv
cp -n .env.example .env
make model-status
make bootstrap
```

`make venv` installs the Python lockfile (set `UV=/path/to/uv` when needed). The example environment points to the existing local inference service at `http://127.0.0.1:8011/v1`. If the installed systemd model unit is inactive, run `make model-start` and wait for `curl -fsS http://127.0.0.1:8011/v1/models` to list `qwen3.6-35b-a3b`.

Bootstrap reuses the Spark image `csci5551-room-memory:humble`, mounts this checkout at `/project`, and builds the three ROS packages. A local build of the image uses `docker/Dockerfile` and the prepared Spark base `memorynavi:humble-uv-20260812`. The course container is `csci5551-course-slim`, ROS domain **69**, Webots port **1251**. To use a second checkout on the same machine, export a distinct `ROBOT_DOCKER_CONTAINER`, `ROS_DOMAIN_ID` and `WEBOTS_PORT` before bootstrap and keep those settings for all commands.

Install the apartment snapshot in each fresh checkout. Git contains the JSON and frame indices. The checksummed release supplies the 240 corresponding RGB-D bundles. If you already have the archive on Spark, set `ARCHIVE` to its local path and skip the download.

```bash
ARCHIVE=results/handoff/complete_apartment_b1b2_20261115.tar.gz
gh release download phase2-handoff-20261115 --repo Kuko1414/CSCI5551_MemoryNavi \
  --pattern complete_apartment_b1b2_20261115.tar.gz --dir results/handoff
.venv/bin/python scripts/spatial_memory.py install "$ARCHIVE" \
  --sha256 141abc3afaaae61161331c553e0457ba5f7abe914ef5450d37fb13dbdf86bc7d \
  --root memory/complete_apartment/snapshot_v1
.venv/bin/python scripts/spatial_memory.py inspect memory/complete_apartment/snapshot_v1
```

The expected snapshot is `0ccffe17f2f1a08721e3`, with 8 regions, 194 objects and 7 candidate connections. [Snapshot and image format](docs/SPATIAL_MEMORY_V2.md)

## Run a demonstration

```bash
make up
make status
make sensors
.venv/bin/python main.py "Find the refrigerator in the kitchen, approach it, confirm it in the current image, and stop."
make stop
```

`make up` launches the normal simulation bridge and Nav2. `make sensors` writes the current camera image and sensor measurements to `results/bringup/`. Each invocation of `main.py` creates an isolated task, streams progress on stderr and prints its result on stdout. Select a memory policy with `--policy` (default `selective`). Task artifacts default to `results/tasks/`. The demo uses thinking off, up to 50 model requests per task and an output limit of 32,768 tokens per request. Set `--max-requests` to override the request budget.

## Run or score an experiment

Use `make evaluation` to launch the evaluation bridge and Nav2. Switch between demo and evaluation with `make stop` first. The evaluation bridge restores each episode and records evaluator-only telemetry. The batch command runs 12 pilot slots, computes a shared budget, and uses signed visual reviews before running 60 matched comparison slots. New batches use the v2 profile with navigation thinking off and a ceiling of 50 model requests per task. Time budgets are set by the same pilot protocol. The archived Phase D v1 batch used thinking on and 40 requests. [Batch and offline scoring commands](evaluation/PHASE2_BATCH.md) · [Chinese run guide](docs/PHASE2_FORMAL_RUNS.md)

The original Phase D runs used commit `8c34d1f`. Keep their output and protocol together. New runs from the course edition use their own batch directory and record the current commit.

For the host and ROS regression suites, use `make test` after bootstrap while the container is running. Use `make test-local` for host-only checks. The ROS tests cover the synchronized observation headers, measured frame projection, scene geometry and apartment assets.

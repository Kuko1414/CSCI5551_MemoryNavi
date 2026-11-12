# 面向低成本室内机器人导航的选择性房间记忆

[English](README.md) | **简体中文**

CSCI5551 课程项目，研究机器人如何选择和使用已知房间记忆来完成室内导航。主要输入为 **JSON 历史记忆＋当前 RGB 图像**。Webots 提供仿真和真值定位，ROS 2 与 Nav2 负责几何执行。

项目以 **Linux 为运行环境，Windows 仅用于开发**。Linux 运行 Webots、ROS 2 Humble/Nav2 和单个 Agno Agent；可选 Windows 开发入口使用原生 Webots R2025a（NVIDIA 渲染）＋Docker ROS/Nav2。正式三策略实验仍通过独立的 ROS 任务节点运行。

**当前状态：开发原型。** 最近任务使用完整 Linux 仿真容器。两项卧室找床复测仍受阻；doorway 复测已回正，但未完成两侧观察，完整公寓探索尚未通过验收。双模型 pilot、共享预算及计划中的 120 次正式实验尚未完成。`complete_apartment` 没有正式语义记忆快照和评分任务。见 [项目思想](PROJECT_INTENT.md)、[当前结构](structure.md) 和 [真实进度与证据](PROGRESS.md)。

## 从这里开始

当前主入口是 `main.py`：Python 代码自动装配任务、提示词、skill 和 tools，Agent 执行完任务后打印 `result.content`。它不会打开聊天窗口、启动 AgentOS 或等待 `input()`。

| 你要怎么用 | 入口 |
|---|---|
| 从终端或其他程序启动一次任务 | `uv run --locked python main.py "你的任务"` |
| 执行 Python 中预设的任务 | `uv run --locked python main.py` |
| 在同步 Python 程序中调用 | `from agent import run_task` |
| 在异步程序中调用 | `from agent import arun_task` |
| 可选：终端连续聊天 | `uv run --locked python -m agent.cli` |
| 可选：HTTP / 网页服务 | `agent.service` / `agent.manage`，脚本执行任务不需要它们 |

先阅读 [Linux 安装启动](#linux-安装启动) 配置依赖和模型，再选择机器人运行栈：

| 机器人运行栈 | 接下来阅读 |
|---|---|
| 最近任务使用的完整 Linux 仿真容器 | [完整 Linux 仿真容器](#完整-linux-仿真容器)；随仓 Compose 使用 Windows/WSLg 图形挂载 |
| 已有 Spark/Linux 宿主与 Webots Flatpak | [Linux 安装启动](#linux-安装启动) 的第 3 步 |
| 可选 Windows 原生 Webots 图形＋Docker ROS | [Windows 开发环境](#快速开始windows-开发环境) |

然后阅读 [脚本使用](#脚本使用)、[Python 接口](#python-接口)、[完整用例](#完整用例) 和 [常见问题](#常见问题)。纯文本和只读本地记忆用例不需要机器人环境。

## Linux 安装启动

以下命令全部在仓库根目录运行。

### 1. 准备环境

宿主需要 Python >=3.10、[uv](https://docs.astral.sh/uv/)，以及能访问的 Qwen 兼容 API。机器人任务还需要运行中的 Docker、项目 ROS 2 Humble/Nav2 容器和已连接的 Webots 仿真。

`main.py` 负责启动一次 Agent 任务，**不会自动启动模型服务、Docker、Webots 或 ROS**。纯文本任务只需要模型 API；限制为 `RoomMemoryTools()` 的 Python 任务需要 API 和本地记忆/地图，不需要 ROS。具体见后面的用例。

新工作区首次安装依赖并建立配置：

~~~bash
uv sync --locked
cp .env.example .env
~~~

已有工作区保留原来的 `.env`，拉取依赖变更后运行 `uv sync --locked`。

### 2. 配置模型与场景

编辑 `.env`。下面配置与本节的 Linux Layout A 启动步骤对应；模型地址、key 和服务模型 ID 按自己的部署替换：

~~~dotenv
QWEN_BASE_URL=http://127.0.0.1:8011/v1
QWEN_API_KEY=replace-with-your-personal-team-key
QWEN_MODEL=qwen3.6-35b-a3b
ROBOT_RUNTIME=docker
ROBOT_DOCKER_CONTAINER=csci5551-room-memory
ROBOT_DOCKER_ENTRYPOINT=/usr/local/bin/room-memory-entrypoint
ROOM_MEMORY_LAYOUT=layout_a
~~~

| 配置项 | 含义 |
|---|---|
| `QWEN_BASE_URL` | 当前机器能访问的 OpenAI 兼容 API，包含 `/v1` |
| `QWEN_API_KEY` | 该接口使用的 key |
| `QWEN_MODEL` | API 实际提供的模型 ID，不是本地权重目录名 |
| `ROBOT_RUNTIME` | Linux 宿主使用 `docker`；Agent 已在仿真容器内时使用 `local` |
| `ROBOT_DOCKER_CONTAINER` | 包含本项目 ROS 工具的容器 |
| `ROBOT_DOCKER_ENTRYPOINT` | 在该容器中加载 ROS / 项目安装环境的入口 |
| `ROBOT_ROS_ENTRYPOINT` | `local` 模式的 ROS 入口，默认 `/usr/local/bin/sim-entrypoint.sh` |
| `ROOM_MEMORY_LAYOUT` | 记忆和地图场景，必须与实际加载的世界一致 |
| `QWEN_TIMEOUT_SECONDS` | 可选独立客户端参数，不配置 Agno 任务接口的超时 |

不同运行栈的默认值：

| 运行栈 | 容器 | 入口 |
|---|---|---|
| Linux 项目栈 | `csci5551-room-memory` | `/usr/local/bin/room-memory-entrypoint` |
| Windows 原生 Webots 开发栈 | `csci5551-native-ros-1` | `sim-entrypoint.sh` |
| 完整仿真 Compose 镜像 | `csci5551-simulation-simulation-1` | `sim-entrypoint.sh` |

`.env` 中的显式值会覆盖平台默认值，从 Windows 迁移配置时要同时核对容器和入口。[.env.example](.env.example) 默认场景是 `complete_apartment`，本节操作需改为 `layout_a`。调用方已设置的环境变量优先于 `.env`。

完整仿真镜像包含 Webots、ROS 和 ROS 侧工具脚本，不自动安装完整 Agno 应用和 venv。可以直接在当前工作区运行 Agent，明确配置 Docker 容器和入口；也可以使用 [完整 Linux 仿真容器](#完整-linux-仿真容器) 中另外准备的容器内独立部署。

先检查 API 连通性，不执行导航任务：

~~~bash
uv run --locked python -m clients.qwen_client --models
~~~

该命令列出接口模型，用实际服务 ID 填写 `QWEN_MODEL`；它不会启动模型服务。

### 3. 启动 Linux 机器人环境

最近任务使用的完整容器请接着阅读 [完整 Linux 仿真容器](#完整-linux-仿真容器)。本步骤以下命令仅针对保留的 Spark/Flatpak 栈。

以下命令针对已有 Spark/Linux 栈。首次构建要求本地已有 `memorynavi:humble-uv-20260812` 基础镜像，以及能通过 X11 运行的 Webots Flatpak（`com.cyberbotics.webots`）。[docker/Dockerfile](docker/Dockerfile) 依赖这个基础镜像，这些步骤不是任意 Linux 新机器的完整安装器。

基础环境已备好、但项目容器和 ROS 安装尚未构建时，先执行一次：

~~~bash
python3 scripts/bootstrap.py
~~~

再启动 Webots/bridge 和 Nav2：

~~~bash
python3 scripts/project.py start --layout layout_a
python3 scripts/project.py nav --layout layout_a
python3 scripts/project.py status
python3 scripts/inside.py ros2 node list
python3 scripts/inside.py ros2 lifecycle get /bt_navigator
~~~

节点列表应包含 bridge 和 Nav2，导航器应报告 `active`。如果对应场景的栈已经启动，直接复用。

这个启动器的 `--layout` 只接受 `layout_a`、`layout_b`。若已有 `complete_apartment` 仿真，沿用其启动器，并将容器、入口和记忆场景配置为对应值。[compose.simulation.yaml](compose.simulation.yaml) 当前含 WSLg 专用挂载和设备配置，不是通用原生 Linux 图形配置。

当前 Agno 任务入口使用 `start` + `nav`。`make up` / `project.py up` 还会启动另一套正式 `task_server`。同一时间只运行一套导航任务。

### 4. 执行第一个任务

~~~bash
uv run --locked python main.py "查询房间记忆，汇总已有几何区域和语义记录，不执行移动或转向。"
~~~

脚本读取模型配置、追加提示词、预加载所选 skill、注册 tools，完成任务后输出最终内容。默认启动器也提供机器人 tools；后面的“只读记忆”Python 用例会显式限制可用项目工具。

当前入口等待完整结果后再打印，并非实时进度流；模型或工具执行期间没有输出，不表示它在等待聊天输入。

### 5. 结束运行

脚本执行完会退出，Webots、ROS 和模型服务继续运行，供下一次任务使用。中断机器人任务后，在 bridge 仍运行时使用匹配当前栈的 `.env` 调用已有停车工具，不请求模型：

~~~bash
uv run --locked python -c "import asyncio; from agent.tools.stop import stop; print(asyncio.run(stop()))"
~~~

结果应为 `motion_enabled=false`，实测速度已停稳；仿真服务继续运行。

停车后，关闭保留的 Spark/Flatpak 栈：

~~~bash
python3 scripts/project.py stop
~~~

完整仿真容器使用下一节的独立关闭命令。

## 完整 Linux 仿真容器

本路径在 `csci5551-simulation-simulation-1` 内运行 Webots R2025a、bridge 和 ROS 2 Humble/Nav2，不自动启动模型服务、Agno、`memory_server` 或正式 `task_server`。世界和配置正确且已经运行时，直接复用现有容器。

### 1. 构建并启动

随仓 [compose.simulation.yaml](compose.simulation.yaml) 使用 Windows 开发宿主的 Docker Desktop/WSLg 挂载和 `/dev/dxg`。容器内进程是 Linux 进程；原生 Linux 宿主使用前，需要按自身图形环境调整挂载和设备配置。使用随仓 WSLg 配置时：

~~~bash
docker compose -f compose.simulation.yaml --progress plain build
docker compose -f compose.simulation.yaml up -d --force-recreate
docker compose -f compose.simulation.yaml ps
~~~

默认场景为 `complete_apartment`。重建容器会重新启动世界；在原位置继续任务时跳过这些命令。仅执行 `docker restart` 会继续使用旧容器镜像，不会部署新构建。

### 2. 配置 Agent

保留前面配置的模型 API，在工作区 `.env` 中使用以下机器人配置：

~~~dotenv
ROBOT_RUNTIME=docker
ROBOT_DOCKER_CONTAINER=csci5551-simulation-simulation-1
ROBOT_DOCKER_ENTRYPOINT=/usr/local/bin/sim-entrypoint.sh
ROOM_MEMORY_LAYOUT=complete_apartment
~~~

首次任务前执行 `uv sync --locked`。模型 API 必须能从 Agent 所在机器访问。最近任务沿用已有 OpenRouter `qwen/qwen3.6-35b-a3b` 配置，与仿真镜像独立；模型 ID 以所用接口实际提供的为准。

### 3. 确认 Nav2 及其参数

~~~bash
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 lifecycle get /bt_navigator
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /local_costmap/local_costmap plugins
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /planner_server GridBased.plugin
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /behavior_server min_rotational_vel
~~~

预期为导航器 `active`，局部插件只有 `obstacle_layer`、`inflation_layer`，规划器为 `nav2_smac_planner/SmacPlannerLattice`，最小转速为 `0.04`。[docker/run-simulation.sh](docker/run-simulation.sh) 生成 `/tmp/room-memory/nav2_agent.yaml`，通过源码 launch 的 `nav2_params` 参数加载。基础 YAML 本身不能证明运行节点已使用正确参数。

`scripts/inside.py` 固定连接 `csci5551-room-memory`，不会查询此完整仿真容器，也不读取 `ROBOT_DOCKER_CONTAINER`。

### 4. 执行任务并停车

工作区 Agent 配置完成后：

~~~bash
uv run --locked python main.py "保持原地，读取正前方相机和雷达，不移动或转向，然后停车汇报实际观察。"
uv run --locked python -c "import asyncio; from agent.tools.stop import stop; print(asyncio.run(stop()))"
~~~

第二条直接停车，不调用模型。先通过第一项观察确认连接到了正确场景，再执行导航用例。

可选容器内独立部署：完整 Agent 工作区、`.env`、skill、地图/记忆和锁定依赖放在 `/opt/task-agent`，使用独立 `/opt/task-agent-venv`。ROS 脚本仍在 `/project/agent/tools/`，该处不能放 Agent Toolkit `room_memory.py`。如果已按最近复测准备好这一独立部署，可以执行：

~~~bash
docker exec -w /opt/task-agent -e ROBOT_RUNTIME=local -e ROOM_MEMORY_LAYOUT=complete_apartment csci5551-simulation-simulation-1 /opt/task-agent-venv/bin/python main.py "读取正前方相机，然后停车汇报真实图像。"
~~~

`local` 使用 `/usr/local/bin/sim-entrypoint.sh` 和 `/usr/bin/python3` 执行 ROS 子进程，无需挂载 Docker socket。`.env` 放在独立 Agent 根目录，不进入镜像构建。仿真 Dockerfile 不会创建 `/opt/task-agent*` 或安装 Agno；重建容器后须重新准备这一手工部署，或改用宿主工作区运行 Agent。

### 5. 日志与关闭

~~~bash
docker exec csci5551-simulation-simulation-1 tail -n 60 /tmp/room-memory/nav.log
docker compose -f compose.simulation.yaml stop
~~~

第一条读取 Nav2 日志，第二条停止整套仿真，仅在结束使用时执行。Webots/bridge 日志分别为 `/tmp/room-memory/webots.log` 和 `bridge.log`；人工重载的 Nav2 可能使用其他日志文件。仅结束 `main.py` 不会关闭仿真。

## 脚本使用

### 在代码中指定任务

[main.py](main.py) 中可以直接修改三个默认值：

~~~python
TASK = "查询当前场景的房间记忆，汇总已有几何区域和语义记录。"
INSTRUCTIONS = ["用中文，根据真实工具结果汇报。"]
SKILL_NAMES = ["indoor-exploration"]
~~~

文件中的 `run_task(..., tools=default_tools())` 提供五个机器人函数和只读记忆 Toolkit。要换工具列表，修改该调用，具体见下面的 Python 用例。

~~~bash
# 执行 main.py 中的 TASK。
uv run --locked python main.py

# 本次只覆盖任务文本。
uv run --locked python main.py "观察正前方，汇报实际可见内容。"

# 传入明确任务，并延续已有文本会话。
uv run --locked python main.py --session-id inspection-01 "总结之前的观察。"

# 只查看参数，不调用模型。
uv run --locked python main.py --help
~~~

CLI 参数只有任务文本与 `--session-id`；提示词、skill 选择和 tools 在 Python 中配置。不传任务始终执行 `TASK`，即使同时指定了 `--session-id`。

若已激活项目虚拟环境，直接使用 `python main.py "你的任务"` 即可；`uv run --locked` 会自动选择仓库锁定的运行环境。

## Python 接口

### 完整调用示例

下面代码可作为仓库根目录中一个 Python 脚本的内容：

~~~python
from agent import run_task
from agent.definition import default_tools

result = run_task(
    "查询房间记忆，汇总可用区域。",
    instructions=["根据真实工具结果，用中文汇报。"],
    skill_paths=["agent/skills"],
    skill_names=["indoor-exploration"],
    tools=default_tools(),
    session_id="inspection-01",
)
print(result.content)
print(result.session_id)
~~~

通过 `uv run --locked python your_script.py` 执行自己的脚本。从仓库根目录运行，确保能导入 `agent` 并解析相对 skill 路径；当前项目不会安装成系统级 Python 包。

| 参数 | 默认值 | 行为 |
|---|---|---|
| `task` | 必填 | 传给模型的任务 |
| `instructions` | `None` | 字符串或字符串列表，追加到基础身份提示词 |
| `skill_paths` | 项目 `agent/skills` 目录 | 原生 `LocalSkills` 加载的目录列表，相对路径以工作目录为准 |
| `skill_names` | `("indoor-exploration",)` | 在首次模型请求前注入完整正文的 skill 名称 |
| `tools` | `None` | 使用项目默认工具；传入显式列表时替换项目工具 |
| `session_id` | `None` | 不传则新建会话；相同 ID 可读取已存文本历史 |

skill 名称须与已加载 `SKILL.md` 的 `name` 一致。`skill_names=[]` 只关闭正文预加载，已加载 skill 仍保留原生发现/访问工具。`skill_paths=[]` 表示不加载 skill，应同时设置 `skill_names=[]`。同理，`tools=[]` 仅移除项目 tools；若仍加载 skill，原生 skill 访问工具仍存在。纯文本模式将这三项都设为空列表。

`run_task()` 等待任务完成，返回原生 Agno `RunOutput`：`content` 是模型结果，`session_id` 是会话 ID，`run_id` 是本次运行 ID。每次调用创建一个 Agent，结束后关闭本次模型 HTTP 客户端；机器人工具内部仍使用异步执行。

### 异步程序调用

程序已有事件循环时使用 `arun_task()`：

~~~python
import asyncio
from agent import arun_task

async def main():
    result = await arun_task(
        "查询已有房间记忆。",
        session_id="inspection-01",
    )
    print(result.content)

if __name__ == "__main__":
    asyncio.run(main())
~~~

已有 async 函数中直接 `await arun_task(...)`；同步 `run_task()` 内部使用 `asyncio.run()`，适用于普通同步调用方。

### 其他程序启动脚本

定时任务、GPT 工具或其他程序可以启动同一个任务脚本：

~~~python
import subprocess
from pathlib import Path

project = Path("/path/to/CSCI5551_MemoryNavi")
subprocess.run(
    ["uv", "run", "--locked", "python", "main.py",
     "查询房间记忆，汇总已有区域。"],
    cwd=project,
    check=True,
)
~~~

将 `project` 换成真实工作区路径。该方式使用项目 `.env`，并在调用方终端打印结果；调用方需要获取 `RunOutput` 对象时，直接使用 Python 接口。

## 完整用例

下面是任务与接入方式示例，不代表新增的导航实测结果。

### A. 只测试模型，不使用 ROS

只需模型 API 与 Python 依赖：

~~~python
from agent import run_task

result = run_task(
    "用一句简短中文回复。",
    skill_paths=[],
    skill_names=[],
    tools=[],
)
print(result.content)
~~~

### B. 只查询本地记忆，不提供机器人工具

模型可以读记忆，项目机器人函数不会注册：

~~~python
from agent import run_task
from agent.tools.room_memory import RoomMemoryTools

result = run_task(
    "从记忆列出当前场景的房间和导航点，区分几何信息与语义记录。",
    skill_paths=[],
    skill_names=[],
    tools=[RoomMemoryTools()],
)
print(result.content)
~~~

先设置正确的 `ROOM_MEMORY_LAYOUT`。这个用例只需要模型 API 与本地地图/记忆，不需要 Webots 或 ROS。语义记录为空不表示没有已知几何。

### C. 在运行中的仿真观察或导航

需要模型 API、Webots、bridge 和 Nav2 已就绪。

~~~bash
# 前方观察会先停止此前运动，再取得图像。
uv run --locked python main.py "观察正前方并读取雷达，汇报当前状态，不导航、不转向。"

# 此任务可能实际移动车体。
uv run --locked python main.py "先查询已有房间，选择一个记忆返回的导航点并前往，再观察正前方，停车并报告实际结果。"
~~~

探索 skill 已自动注入，任务中无需再写“请先加载 skill”。使用当前场景记忆返回的坐标，不猜坐标；模型表示完成不等于独立证明物理到达，也不是正式实验成功判定。

### D. 注入自己的工具

tools 可使用带类型的普通 Python 函数、异步函数或 Agno Toolkit：

~~~python
from agent import run_task

async def read_inspection_label() -> dict:
    """Return the label for this scripted inspection."""
    return {"label": "inspection-01", "source": "script"}

result = run_task(
    "用提供的工具读取巡检标签并汇报。",
    instructions=["使用真实工具返回值。"],
    skill_paths=[],
    skill_names=[],
    tools=[read_inspection_label],
)
print(result.content)
~~~

机器人任务还需要额外工具时，从 `agent.definition` 导入 `default_tools`，传入 `tools=[*default_tools(), read_inspection_label]`。

### E. 添加或选择 Skill

已有 skill 位于 [agent/skills/indoor-exploration/SKILL.md](agent/skills/indoor-exploration/SKILL.md)。添加自定义 skill 时，先创建 `my_skills/inspection-report/SKILL.md`：

~~~markdown
---
name: inspection-report
description: 汇总巡检任务返回的证据。
---

# 巡检报告

说明观察到了什么、证据来自哪个工具、哪些信息仍未知。
~~~

再通过路径和匹配的名称加载：

~~~python
from agent import run_task

result = run_task(
    "根据当前房间记忆生成简短巡检报告。",
    skill_paths=["agent/skills", "my_skills"],
    skill_names=["indoor-exploration", "inspection-report"],
)
print(result.content)
~~~

先创建该文件，再运行这段示例。所选 skill 正文会在推理前注入，但 skill 自身不会自动执行 Python 函数；模型执行任务时仍从已注册 tools 中选择调用。

### F. 找床或左右观察

在运行中的 `complete_apartment` 世界，以下独立任务使用 `main.py` 已选择的 skill：

~~~bash
uv run --locked python main.py "请去room_1卧室找到床，靠近到距离床不超过0.75米，用当前相机确认目标后停车，并报告是否完成。"
uv run --locked python main.py "请去room_2卧室找到床，靠近到距离床不超过0.75米，用当前相机确认目标后停车，并报告是否完成。"
uv run --locked python main.py "保持原地，使用doorway左右各观察一次并恢复开始朝向。不要平移；然后停车，转动失败请如实报告。"
~~~

逐条执行，每次从机器人的实际位置新建会话；启动脚本和新会话都不会复位世界。找床距离须由新 RGB 帧和正确床表面选框测得。doorway 完成要求两侧 `rotation.completed` 和 `heading_restored` 都为 true；只回正不代表完整观察，最近受阻起点复测已出现这种情况。

## 会话、结果与排查

### 延续会话

~~~bash
uv run --locked python main.py --session-id inspection-01 "查询房间记忆。"
uv run --locked python main.py --session-id inspection-01 "总结上次查询，不移动。"
~~~

文本历史保存在 `agent/.runtime/sessions.db`，最近四轮进入上下文。图片用于当轮观察，不写入后续历史；房间记忆另存 JSON，新发现不会自动写入。独立任务不传 ID 或换一个 ID；复用 ID 是延续上下文，不是续跑中断的物理动作。

### 解读结果

`RunOutput.content` 是 Agent 报告。进程正常退出或 `task_finished=true` 表示本轮结束，不表示机器人满足了全部要求。程序需要证据时，查看实际工具结果：

~~~python
# 已通过run_task(...)或await arun_task(...)取得result后：
print(result.content)
for call in result.tools or []:
    print(call.tool_name, call.result)
~~~

| 任务 | 应查看的证据 |
|---|---|
| 到达导航点 | 原生动作状态、`arrived`、实际终态位姿和目标误差 |
| 找到物体且距离≤0.75米 | 新 RGB 中目标正确、选框表面测距正确、最终停车停稳 |
| doorway 观察 | 两侧转动完成、已回正、无平移 |

中止的动作仍可能返回图像或部分位移，最终报告也可能与工具结果矛盾；保留原文并记录未满足项。这些开发检查不替代正式独立实例边界评分。启动器不会自动创建 `results/` 实验目录；需要归档时，由调用脚本保存返回的 run 和独立遥测。

### 常见问题

| 现象 | 检查内容 |
|---|---|
| `KeyError: QWEN_...` | 仓库根目录创建 `.env`，填齐三个模型配置项 |
| 连接失败 / 401 / 模型不存在 | 用独立客户端核对 API 地址、key 和实际服务模型 ID |
| Docker 连接失败 | 使用机器人 tools 时需启动 Docker daemon |
| 找不到容器或入口脚本 | 同时核对 `ROBOT_DOCKER_CONTAINER` 和 `ROBOT_DOCKER_ENTRYPOINT` |
| ROS 侧 `room_memory.py` 报 `ModuleNotFoundError: agno` | 宿主专用 Toolkit 遮蔽了已安装 ROS 包；将其与 ROS 工具脚本分开，不通过在 ROS 中安装 Agno 掩盖冲突 |
| 记忆为空或读错场景 | `ROOM_MEMORY_LAYOUT` 与世界一致，区分几何计数与语义计数 |
| 自定义 skill 加载失败 | 创建 `SKILL.md`、核对目录，名称与 frontmatter 的 `name` 一致 |
| `asyncio.run() cannot be called from a running event loop` | 在已有事件循环中使用 `await arun_task(...)` |
| 启动后暂时没有终端输出 | 当前入口在完整任务完成后打印，不是等待交互输入 |
| 工具等待 / ROS 操作超时 | 检查bridge观察服务和Nav2 active状态；Agent地图导航上限为120秒仿真时间，服务调用仍按墙钟计时 |
| Spin报`Collision Ahead - Exiting Spin` | 查看当前雷达/局部图和实际转角，并按上方命令核对已加载插件与Spin参数；正确参数不代表任何窄处都可转动 |
| 重建镜像看起来未生效 | 准备重启世界时，重建容器以部署新镜像；仅restart旧容器仍使用其原镜像 |
| 报告说完成，但侧向观察失败 | 同时核对两侧`rotation.completed`和`heading_restored`；`task_finished`不是成功标志 |

Spark 启动器日志在 `.runtime/`，完整仿真 ROS 日志在容器 `/tmp/room-memory/`，会话在 `agent/.runtime/`。程序处理结果时使用 `RunOutput` 字段，控制台日志不是稳定 JSON 协议。任务封装不增加自定义重试、任务预算或独立成功评分器。

### 实现说明

[agent/definition.py](agent/definition.py) 构造原生 Agno Agent，[agent/runner.py](agent/runner.py) 提供同步/异步任务接口。原生 `OpenAILike` 使用 `request_params={"parallel_tool_calls": False}` 与 `stop=["</tool_call>"]`。已观察到供应商在 parallel=false 时仍返回多个调用；stop 行为依赖供应商解析，不保证执行级互斥。没有自定义模型子类或工具队列。

任务接口使用 `stream=False` 返回完整结果，工具与图片仍在 run 内照常处理；可选 `agent.cli` 保留原生流式。上述两种任务 API 都不需要 AgentOS。

## 研究范围

三种策略共享观察、几何、接地、导航执行器和停止规则：

| 策略 | 先验语义记忆 |
|---|---|
| `task_only` | 无；使用当前观察与公共几何探索点 |
| `complete` | 所有房间记录 |
| `selective` | 当前房间、检索候选房间及必要连接；支持追加检索 |

模型负责语义决策，代码负责目标接地、规划、运动和停止。在线检索与模型上下文不得读取任务答案、评分专用物体身份或任务专用最优路线。成功必须来自实际导航与独立评分。

实验 VLM 只允许 `Qwen/Qwen3.6-35B-A3B`、`Qwen/Qwen3.8-27B`、`Qwen/Qwen3.8-Flash-Next`，见 [模型白名单](configs/model_allowlist.json)。跨模型比较描述具体部署配置，包含架构、量化和实测资源；MoE 总参数与激活参数分开记录。当前所有正式 profile 仍为 `formal_ready=false`。

## 快速开始：Windows 开发环境

所有命令从仓库根目录运行。需要 Windows、PowerShell、启用 Linux 容器/WSL2 的 Docker Desktop、[uv](https://docs.astral.sh/uv/) 及可访问的 Qwen 兼容 API。

### 1. 安装依赖并配置 API

```powershell
uv sync --locked
Copy-Item .env.example .env
```

Windows 使用 SQLAlchemy 官方纯 Python wheel，避免其可选 `.pyd` 扩展被应用控制策略拦截。已有环境拉取这项依赖修复后，再运行一次 `uv sync --locked`。

首次安装时编辑本地 `.env`：

| 变量 | 用途 |
|---|---|
| `QWEN_BASE_URL` | 自己的 OpenAI 兼容 API 地址，包含 `/v1` |
| `QWEN_API_KEY` | 本人的 API key |
| `QWEN_MODEL` | 接口实际提供的模型 ID |
| `ROBOT_RUNTIME` | 当前 Windows 栈使用 `docker` |
| `ROBOT_DOCKER_CONTAINER` | 可选覆盖；Windows 默认 `csci5551-native-ros-1` |
| `ROBOT_DOCKER_ENTRYPOINT` | 可选覆盖；Windows 默认 `sim-entrypoint.sh` |
| `ROOM_MEMORY_LAYOUT` | `complete_apartment`、`layout_a` 或 `layout_b`，须与当前世界一致 |

[.env.example](.env.example) 中的地址是小组部署样例，应按自己的环境修改。`QWEN_TIMEOUT_SECONDS` 供独立客户端使用，Agno 模型不读取它。`.env` 与凭据仅保留在本地。

### 2. 准备 Webots 与 ROS 镜像

新机器先下载/解压官方 Windows Webots，再构建仿真基础镜像与原生 ROS 镜像：

```powershell
.\scripts\setup-webots-windows.ps1
docker compose -f compose.simulation.yaml --progress plain build
docker compose -f compose.native.yaml --progress plain build
```

基础镜像构建会下载 Webots 及官方离线资产。原生镜像基于 `csci5551-simulation:humble-r2025a`；Windows 应用解压到 `.runtime/webots-R2025a/`。已有环境只需在源码或镜像输入变化后重建相关部分。

### 3. 启动仿真

```powershell
.\scripts\native-stack.ps1 start complete_apartment on
.\scripts\native-stack.ps1 status
```

`on` 保留 Webots 主画面渲染，`off` 关闭主视图但继续运行传感器。控制器通过本地 Docker exec 转发器及无损压缩连接。ROS 域为 `55`，控制器端口为 `1235`。

这是可选的原生图形开发路径，最近任务使用的是 [完整 Linux 仿真容器](#完整-linux-仿真容器)。同一时间只运行一套仿真，旧 WSL/Spark 启动器是其他入口。

### 4. 启动 Agent

```powershell
uv run --locked python main.py
```

脚本执行 Python 中定义的任务，完成后打印结果；也可覆盖任务或延续已有会话：

```powershell
uv run --locked python main.py "请介绍一下自己。"
uv run --locked python main.py --session-id task-session "查询已有房间记忆。"
```

启动器不启动 HTTP 服务，也不需要 AgentOS。交互终端聊天仍可选用 `uv run --locked python -m agent.cli`；`agent.service` / `agent.manage` 保留为可选网页入口。

Agent 任务示例：

> 使用 indoor-exploration，先查询已有记忆，再探索附近尚未观察的区域，找到一个可辨认的房间后停车并汇报依据。

仿真单独停止：

```powershell
.\scripts\native-stack.ps1 stop
```

## 机器人工具

| 工具 | 实现文件 | 行为 |
|---|---|---|
| `get_observation(direction)` | [get_observation.py](agent/tools/get_observation.py) | RGB、实际位姿、观察编号和转向结果 |
| `navigate_to(...)` | [navigate_to.py](agent/tools/navigate_to.py) | 基于实时雷达的局部移动，或已知地图点的全局导航 |
| `stop(enabled=False,finish=False,report="")` | [stop.py](agent/tools/stop.py) | 关闭电机并返回停稳状态；finish=True在停车后结束整个Agno任务 |
| `pose_projection(x,y)` / `pose_projection(observation_id=...,bbox=...)` | [pose_projection.py](agent/tools/pose_projection.py) | 已知地图点距离，或同帧RGB-D目标表面距离与计算接近点 |
| `check_occupation()` | [check_occupation.py](agent/tools/check_occupation.py) | 雷达八扇区及整车运动空间测量 |

[agent/ros_transport.py](agent/ros_transport.py) 在指定容器执行各工具的 ROS 部分。`ROBOT_RUNTIME=wsl` 可选择保留的 WSL 入口。

下面的工具调用片段展示模型可提供的参数，不是独立脚本。这些机器人函数是异步函数，直接 Python 调用需要导入后 `await`；要执行 Agent 任务，使用前面完整的 `run_task()` 示例。

### 相机观察

```python
get_observation(direction="front")
get_observation(direction="left")
get_observation(direction="right")
get_observation(direction="doorway")
```

`front`、`left`、`right` 相对当前朝向请求 0°、+60°、−60°，各返回一帧。侧向使用 Nav2 Spin，结果报告请求与实际转角。中止的 Spin 仍返回当前图像，不能据方向标签认为已经看过侧面。

`doorway` 以同一初始朝向为基准：左 +60°拍照、右 −60°拍照，再请求回正。返回两帧各自的 `rotation.completed` 和 `heading_restored`，三者都为 true 才算完整完成。右段转角按左段结束时的实际朝向计算。相机固定在底盘上，应在窄门洞前有转身空间处观察；该工具不会自动在长路径中插入观察停点。

### 导航与车身几何

```python
navigate_to(direction="front_right", distance=0.4)
navigate_to(direction="back", distance=0.3, linear=0.05)
# 使用记忆返回或为当前场景提供的真实地图坐标：
navigate_to(x=6.6, y=2.2, linear=0.15, angular=0.4)
```

相对方向包括 `front`、`front_left`、`left`、`back_left`、`back`、`back_right`、`right`、`front_right`。代码按实际位姿计算坐标，局部单段最多 0.6 m。必要的 Spin 完成后重读雷达，以整车扫掠可通距离裁剪长度。前进使用 DriveOnHeading，`back` 使用 BackUp 保持朝向后退。局部速度取请求的正上限和配置制动估计；兼容 `reverse=True`，其坐标只提供距离，正后方目标由代码重新计算。

已知地图 `x/y` 使用全局 NavigateToPose，静态地图作为路线参考。Linux/原生开发共享配置从 [configs/nav2.yaml](configs/nav2.yaml) 派生完整轮廓 Smac Lattice 规划器，通过 [configs/navigate_body.xml](configs/navigate_body.xml) 每秒重规划；local costmap 使用实时雷达与膨胀层。路径跟踪与原生行为统一经过 `cmd_vel_nav -> velocity_smoother -> cmd_vel`。临时速度配置和地图目标的 0.03 m / 0.05 rad 容差在退出后恢复。`arrived` 要求原生成功且距计算目标误差不超过 0.03 m；局部裁剪后到达不表示完整请求距离已走完。

原生开发轮廓约 35.3×25.1 cm，四周另有 1 cm padding；0.45 m 膨胀半径是代价场。Nav2 碰撞预测与 Webots 物理碰撞保留。旧工具层 15/30/22 cm 停车/减速/释放门槛、持续距离监督和自动回退已暂停；[motion_execution.py](agent/tools/motion_execution.py) 保留但当前工具不调用。

返回Nav2状态（`4`成功、`5`取消、`6`中止）、`arrived`、起点/目标/终点位姿、误差、观察编号及运动反馈。Agent地图导航等待120秒仿真时间，Spin/直行/后退也按仿真时间等待动作结果；服务调用仍按墙钟计时，正式task_server默认墙钟预算不变。`main.py`没有固有的600秒总限制；外部总墙钟预算应考虑实测仿真速度。失败不报告到达。`stop(False)`取消运动并关闭开关，后续导航会重新启用；最终调用`stop(finish=True,report="实际完成情况")`，由Agno原生post_hook结束run并返回停车结果和报告。普通停车不会结束任务。旧`publish_velocity.py`仅保留历史进程清理支持。

`check_occupation()` 返回八个 45°扇区、原始最近测距、位姿、`body_geometry` 与 `navigation_options`。[body_geometry.py](agent/tools/body_geometry.py) 根据实际 Nav2 轮廓和 scan 计算转向扫掠、直行至首次接触的距离及理想制动速度。`open_directions` 保留原始测距 ≥1 m 的含义，不是运动白名单。`feasible=null` / `collision_checked=false` 表示未检查完整路线；二维扫描、遮挡和控制误差下不能据此保证物理零碰撞。

`pose_projection(x, y)` 返回米制平面欧氏距离，不是图像投影、绕障路径长度或可达性。项目 `map → odom` 为恒等变换，这两个测量工具均不移动车体。

找物使用同一工具的RGB-D模式。以下为异步工具参数示意，框由模型在实际图像中选取，坐标归一化到0..1000：

```python
measurement = await pose_projection(
    observation_id=actual_camera_frame_id, bbox=[400, 250, 700, 800], standoff=0.60,
)
# 只有距离仍大于任务要求时才接近；此后重新拍照、框选、测距。
import json
data = json.loads(measurement.content)
await navigate_to(**data["approach_target"])
```

相机观察将对齐RGB/深度、内参和位姿保存到ROS环境临时目录的`room-memory/observations/<帧号>.npz`，不写语义记忆。RGB-D模式返回ToolResult，content为JSON，images为原图标框和所选区域裁图。`distance_m`为机器人中心到所选可见表面的水平距离；`approach_target`沿观察射线计算，仍由Nav2规划执行。框中部须落在目标上，墙面裁图测得的就是墙面距离；这不是物体包围盒真值距离或独立实例评分。不要将房间落脚点距离、雷达最近回波或RGB目测作为目标测距。移动后使用新的观察帧测量。

完整 Linux 仿真镜像生成共享 Agent 配置：完整矩形车身、Smac Lattice、实时雷达局部地图、Spin 低速收尾和 DriveOnHeading/BackUp 原生制动。启动时明确通过源码 launch 的 `nav2_params` 加载，避开旧安装版 launch 忽略派生配置的问题，无需每次手动补 footprint。基础 `configs/nav2.yaml` 和正式三策略默认配置独立。部署镜像源码变更时需 build 并重建容器；容器内手工同步不会更新镜像。

## 房间记忆

[RoomMemoryTools](agent/tools/room_memory.py) 只暴露 `query_room_memory`，新增/修改方法及注册项保留注释。

下面仅展示 Toolkit 内部方法的调用参数；含必要导入的完整只读 Python 脚本见前面的用例 B。

```python
query_room_memory(kind="room")
query_room_memory(kind="room", query="kitchen")
query_room_memory(kind="room", record_id="kitchen")
query_room_memory(kind="object", query="refrigerator")
query_room_memory(kind="connection", room_id="kitchen")
```

使用概览返回的稳定 ID。每次查询合并公共 `assets/maps/<layout>.geometry.json` 与 `agent/.runtime/room_memory/<layout>.json` 的语义记录；语义文件不存在时读取同场景 `CURRENT` 快照。按当前场景内的 ID 关联：

- room 包含 `geometry`（边界、导航目标和已有 waypoint）、`semantic` 或 null、物体与相邻连接。
- connection 合并已有几何 portal 和语义边；object 保留记录的属性/证据并附房间几何。
- 导航点按 0.25 m 网格的几何净空选择，是机器人落脚点，不是物体坐标、必达目标或任务专用路线。

查询采用大小写不敏感的子串匹配，空格分开的关键词须全部命中，没有 embedding 或自动同义词扩展。空 `query` 列出该类记录。换房间/子任务、重访或缺少上下文时重新查询，同一子任务内复用；每次调用重新读取文件。`observer_pose` 是观察点，不是物体坐标。

当前公寓有八个几何区域和导航点，语义记录为零，也没有已记录 portal/waypoint。缺少记录不能解释为物体或通路不存在，物体通过相机确认。查询不创建/修改记忆文件，也不从 world 真值或评分答案补充物体；新发现仅留会话。`ROOM_MEMORY_LAYOUT` 须与世界一致，切换后重启 Agent。

Agno Toolkit 直接读取这些 JSON，不调用正式 `/query_memory` ROS 服务。`agent/tools/room_memory.py` 属于 Agent 应用，由 `.dockerignore` 从 ROS 镜像排除；放到 ROS 工具脚本旁会遮蔽已安装的 ROS `room_memory` 包。`.dockerignore` 不影响 bind mount，整仓挂载时也须分开 Agent 和 ROS 脚本。Linux 项目栈安装路径是 `/project/ros2_ws/install`，仿真/原生 ROS 镜像是 `/opt/room_memory/install`。ROS 侧脚本不依赖 Agno；可选容器内 Agent 使用独立 venv 和源码目录。

## 独立客户端与 Spark 部署

独立客户端使用同一份本地 `.env`：

```powershell
uv run --locked python -m clients.qwen_client --models
uv run --locked python -m clients.qwen_client --prompt "Describe the image." --image path/to/image.jpg
uv run --locked python -m clients.qwen_client --prompt "Hello" --stream
```

Spark 模型配置见 [configs/qwen36_spark.json](configs/qwen36_spark.json)，由 `scripts/model_service.py start|status|stop` 管理。部署目标是 Qwen3.6-35B-A3B、262,144 token 上下文、单并发请求、4 GiB FP8 KV；需要配置中指定的 Spark 运行时、权重与模型镜像，独立于 Windows 仿真。Flash 保持停止。[scripts/team_api.py](scripts/team_api.py) 管理共享访问，每位协作者使用独立 key。

## 正式 ROS 流程与实验评分

保留的 Spark/Linux 入口需要本地 `memorynavi:humble-uv-20260812` 基础镜像及 Webots Flatpak/X11 环境，容器为 `csci5551-room-memory`。以下命令针对该环境，不是原生 Windows 容器：

```bash
python3 scripts/bootstrap.py
make up LAYOUT=layout_a
make status
make sensors
python3 scripts/project.py switch --layout layout_b
make stop
```

Dockerfile 变化后，`python3 scripts/bootstrap.py --recreate` 重建该项目容器；切图复用现有 Webots 进程。Layout A 的无模型几何检查：

```bash
python3 scripts/inside.py ros2 run room_memory navigate pose
python3 scripts/inside.py ros2 run room_memory navigate reset 1 2 0
python3 scripts/inside.py ros2 run room_memory navigate goto 10 2 0 --timeout 90
python3 scripts/qualify.py --layout layout_a --tag my_check
```

正式模型闭环使用 [configs/models.json](configs/models.json) 中选择的 profile，与 Agno 定义独立。已配置 Spark/Linux 栈上的 pilot 示例：

```bash
python3 scripts/inside.py python3 /project/evaluation/run_episode.py \
  --task layout_a_pilot_o02 --mode model --policy selective \
  --run-id my_selective_plant --budget 360
```

每次尝试使用新 run ID。策略为 `task_only`、`complete`、`selective`，pilot 任务与正式集分开。在线任务节点不读取 [evaluation/answers.json](evaluation/answers.json)，仅独立评分器使用答案。模型请求停止不代表实验成功。

`results/` 保留模型输入、原始输出/usage、图像、导航结果、源码指纹、遥测和评分，失败、取消、超时、预算耗尽均不丢弃。当前资源采样为全主机已用内存，不是模型专属显存。正式共享预算需要双模型×三策略×四任务共 24 条 pilot；120 次运行计划不是已完成实验。

| 组件 | 主要接口 |
|---|---|
| `sim_bridge` | 时钟、odom、TF、RGB/depth、雷达；`/observe`、`/reset_episode`、`/set_motion_enabled` |
| Nav2 | `/navigate_to_pose`、`/spin`、`/drive_on_heading`、`/backup`；已知几何与真值 TF |
| `memory_server` | `/query_memory`，固定策略 JSON 视图 |
| `task_server` | `/run_navigation_task`，语义决策与受限动作执行 |
| 独立评分器 | 读取 `/evaluation/telemetry`，不向模型反馈答案 |

原生 Windows ROS 查询命令：

```powershell
docker compose -f compose.native.yaml exec -T ros sim-entrypoint.sh ros2 node list
docker compose -f compose.native.yaml exec -T ros sim-entrypoint.sh ros2 topic list -t
```

RGB 为 `/camera/image_raw`，深度为 `/camera/depth`，雷达为 `/scan`。相机/雷达使用 BEST_EFFORT，静态地图与静态 TF 使用 RELIABLE/TRANSIENT_LOCAL。导航空闲时相关 topic 不必有新消息。Windows Webots/转发器日志在 `.runtime/native-docker/`，ROS 日志在容器 `/tmp/room-memory/`。

## 仓库结构与本地材料

| 路径 | 内容 |
|---|---|
| `main.py` | Python 任务启动器，代码配置提示词、skill、tools 与任务 |
| `agent/` | Agno 定义、服务、工具、探索 skill |
| `agent/runner.py`、`agent/definition.py` | `run_task` / `arun_task` 接口及按需构造单Agent |
| `ros2_ws/src/` | ROS 接口、仿真桥、记忆/任务节点及 Nav2 启动 |
| `assets/` | Webots 世界、公共地图、评分用场景标注 |
| `memory/` | 版本化房间记忆快照 |
| `evaluation/` | 任务、独立答案/评分、预算与运行计划 |
| `clients/`、`scripts/` | API 客户端、部署与仿真启动器 |
| `configs/`、`docker/` | 模型/导航配置与镜像定义 |
| `compose.simulation.yaml`、`compose.native.yaml` | WSLg宿主上的完整Linux仿真，或可选Windows原生图形 |
| `pyproject.toml`、`uv.lock` | 共用 Python 依赖配置和锁 |

现有详细索引见 [structure.md](structure.md)。`docs/`、`test/`、`tests/`、`results/` 仅留本地，不进入 Git 或 Docker 构建上下文。保留测试集的本地环境可运行 `uv run python -m pytest agent/tests tests clients/tests -q`；全新克隆不包含这些目录。`make test` 面向保留的 Spark 容器，同样需要本地测试文件。测试不能替代物理导航证据。

`.env`、凭据、`.runtime/`、虚拟环境、模型权重、缓存及生成的 ROS 构建产物也被排除。进度和索引中引用的历史运维文档与原始证据是本地材料；不同执行器/世界/快照/profile 版本的开发 smoke 不合并为正式比较结果。

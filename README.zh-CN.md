# 面向低成本室内机器人导航的选择性房间记忆

[English](README.md) | **简体中文**

CSCI5551 课程项目，研究机器人如何选择和使用已知房间记忆来完成室内导航。主要输入为 **JSON 历史记忆＋当前 RGB 图像**。Webots 提供仿真和真值定位，ROS 2 与 Nav2 负责几何执行。

当前 Windows 开发入口使用 **原生 Webots R2025a（NVIDIA 渲染）＋Docker ROS 2 Humble/Nav2＋单个 Agno Agent**。正式三策略实验仍通过独立的 ROS 任务节点运行。

**当前状态：开发原型。** 已记录物理导航和真实模型 smoke 检查，但完整长任务探索、双模型 pilot、共享预算及计划中的 120 次正式实验尚未完成冻结。`complete_apartment` 是开发场景，尚无正式语义记忆快照和评分任务。研究边界见 [项目思想](PROJECT_INTENT.md)，真实进度和证据见 [PROGRESS.md](PROGRESS.md)。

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

首次安装时编辑本地 `.env`：

| 变量 | 用途 |
|---|---|
| `QWEN_BASE_URL` | 自己的 OpenAI 兼容 API 地址，包含 `/v1` |
| `QWEN_API_KEY` | 本人的 API key |
| `QWEN_MODEL` | 接口实际提供的模型 ID |
| `ROBOT_RUNTIME` | 当前 Windows 栈使用 `docker` |
| `ROBOT_DOCKER_CONTAINER` | `csci5551-native-ros-1` |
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

当前 Windows 环境使用原生栈。[compose.simulation.yaml](compose.simulation.yaml) 保留完整 Linux 仿真，使用 WSLg 专用设备/套接字挂载。同一时间只运行一套仿真，旧 WSL/Spark 启动器是其他入口。

### 4. 启动 Agent

```powershell
uv run --locked python -m agent.service
```

访问 [http://127.0.0.1:7777/docs](http://127.0.0.1:7777/docs)，前台按 Ctrl+C 停止。后台服务和 CLI 命令：

```powershell
uv run --locked python -m agent.manage start
uv run --locked python -m agent.manage status
uv run --locked python -m agent.manage stop
uv run --locked python -m agent.cli "请介绍一下自己。"
```

前后台实例共用 `7777` 端口，切换前先停止后台实例。`WinError 10048` 表示端口被占用。`AGNO_HOST` 与 `AGNO_PORT` 可覆盖默认值。

使用 [Agno AgentOS 网页](https://os.agno.com/) 时，Endpoint 填 `http://localhost:7777`，Token 留空。Chrome 若阻止本地回环访问，在该网站设置中允许“本地网络访问”。服务端 CORS 已允许官方网页来源。

Agent 任务示例：

> 使用 indoor-exploration，先查询已有记忆，再探索附近尚未观察的区域，找到一个可辨认的房间后停车并汇报依据。

仿真单独停止：

```powershell
.\scripts\native-stack.ps1 stop
```

## 单 Agent 应用

[agent/definition.py](agent/definition.py) 集中定义唯一 Agent，ID 为 `memorynavi`，注册五个机器人工具与 `RoomMemoryTools()`。[indoor-exploration skill](agent/skills/indoor-exploration/SKILL.md) 通过 Agno `Skills` / `LocalSkills` 加载，任务匹配时由模型用 `get_skill_instructions` 读取正文。skill 不包含预设房间坐标或评分答案。

模型使用 Agno 原生 `OpenAILike`，配置 `request_params={"parallel_tool_calls": False}` 与 `stop=["</tool_call>"]`。当前 OpenRouter Qwen 路由实测会在 parallel=false 时仍返回多个调用，因此以工具结束标记先返回首个工具结果再继续。该行为依赖供应商解析，不保证跨供应商或并发 run 的执行互斥。没有自定义模型类、工具队列或流过滤。

定义未额外设置 token 上限、温度、重试、超时或思考参数，保留原生流式与图片返回。修改定义、工具、skill 或场景配置后需重启服务加载；中断的任务不会自动续跑。

### 会话与流式输出

对 `/agents/memorynavi/runs` 发送表单 POST，相同 `session_id` 延续会话：

```powershell
curl.exe -N http://127.0.0.1:7777/agents/memorynavi/runs `
    -F "message=你好" -F "stream=true" -F "session_id=local-chat"
```

最近四轮 run 的文本历史进入上下文，保存在 `agent/.runtime/sessions.db`。图片用于当轮观察，不写入后续历史。房间记忆是独立 JSON，经记忆工具读取；正式实验策略尚未迁入 Agno。

`stream=True`、`stream_events=True` 提供原生 run、模型、工具与正文事件，直到 `RunCompleted`。客户端须读取完整流，工具正常返回结果及媒体，中间输出不会暂停任务要求确认。

## 机器人工具

| 工具 | 实现文件 | 行为 |
|---|---|---|
| `get_observation(direction)` | [get_observation.py](agent/tools/get_observation.py) | RGB、实际位姿、观察编号和转向结果 |
| `navigate_to(...)` | [navigate_to.py](agent/tools/navigate_to.py) | 基于实时雷达的局部移动，或已知地图点的全局导航 |
| `stop(enabled=False)` | [stop.py](agent/tools/stop.py) | 关闭电机运动、取消运动动作并返回停稳状态 |
| `pose_projection(x, y)` | [pose_projection.py](agent/tools/pose_projection.py) | 当前观察位姿到地图点的直线距离 |
| `check_occupation()` | [check_occupation.py](agent/tools/check_occupation.py) | 雷达八扇区及整车运动空间测量 |

[agent/ros_transport.py](agent/ros_transport.py) 在指定容器执行各工具的 ROS 部分。`ROBOT_RUNTIME=wsl` 可选择保留的 WSL 入口。

### 相机观察

```python
get_observation(direction="front")
get_observation(direction="left")
get_observation(direction="right")
get_observation(direction="doorway")
```

`front`、`left`、`right` 相对当前朝向请求 0°、+60°、−60°，各返回一帧。侧向使用 Nav2 Spin，结果报告请求与实际转角。中止的 Spin 仍返回当前图像，不能据方向标签认为已经看过侧面。

`doorway` 以同一初始朝向为基准：左 +60°拍照、右 −60°拍照，再请求回正，返回两帧标签和 `heading_restored`。相机固定在底盘上，应在窄门洞前有转身空间处观察；该工具不会自动在长路径中插入观察停点。

### 导航与车身几何

```python
navigate_to(direction="front_right", distance=0.4)
navigate_to(direction="back", distance=0.3, linear=0.05)
# 使用记忆返回或为当前场景提供的真实地图坐标：
navigate_to(x=6.6, y=2.2, linear=0.15, angular=0.4)
```

相对方向包括 `front`、`front_left`、`left`、`back_left`、`back`、`back_right`、`right`、`front_right`。代码按实际位姿计算坐标，局部单段最多 0.6 m。必要的 Spin 完成后重读雷达，以整车扫掠可通距离裁剪长度。前进使用 DriveOnHeading，`back` 使用 BackUp 保持朝向后退。局部速度取请求的正上限和配置制动估计；兼容 `reverse=True`，其坐标只提供距离，正后方目标由代码重新计算。

已知地图 `x/y` 使用全局 NavigateToPose，静态地图作为路线参考。原生开发配置从 [configs/nav2.yaml](configs/nav2.yaml) 派生完整轮廓 Smac Lattice 规划器，通过 [configs/navigate_body.xml](configs/navigate_body.xml) 每秒重规划；local costmap 使用实时雷达与膨胀层。临时速度配置和地图目标的 0.03 m / 0.05 rad 容差在退出后恢复。`arrived` 要求原生成功且距计算目标误差不超过 0.03 m；局部裁剪后到达不表示完整请求距离已走完。

原生开发轮廓约 35.3×25.1 cm，四周另有 1 cm padding；0.45 m 膨胀半径是代价场。Nav2 碰撞预测与 Webots 物理碰撞保留。旧工具层 15/30/22 cm 停车/减速/释放门槛、持续距离监督和自动回退已暂停；[motion_execution.py](agent/tools/motion_execution.py) 保留但当前工具不调用。

返回 Nav2 状态（`4` 成功、`5` 取消、`6` 中止）、`arrived`、起点/目标/终点位姿、误差、观察编号及运动反馈。地图导航沿用 120 秒等待，失败不报告到达。`stop(False)` 取消 NavigateToPose、BackUp、DriveOnHeading、Spin 并关闭运动开关，后续导航会重新启用。旧 `publish_velocity.py` 仅保留历史发布进程的清理支持，不注册给 Agent。

`check_occupation()` 返回八个 45°扇区、原始最近测距、位姿、`body_geometry` 与 `navigation_options`。[body_geometry.py](agent/tools/body_geometry.py) 根据实际 Nav2 轮廓和 scan 计算转向扫掠、直行至首次接触的距离及理想制动速度。`open_directions` 保留原始测距 ≥1 m 的含义，不是运动白名单。`feasible=null` / `collision_checked=false` 表示未检查完整路线；二维扫描、遮挡和控制误差下不能据此保证物理零碰撞。

`pose_projection(x, y)` 返回米制平面欧氏距离，不是图像投影、绕障路径长度或可达性。项目 `map → odom` 为恒等变换，这两个测量工具均不移动车体。

## 房间记忆

[RoomMemoryTools](agent/tools/room_memory.py) 只暴露 `query_room_memory`，新增/修改方法及注册项保留注释。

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

`agent/tools/room_memory.py` 仅在宿主运行，由 `.dockerignore` 排除。将它复制进 `/project/agent/tools` 会遮蔽已安装的 ROS `room_memory` 包。ROS 工具应使用 `/opt/room_memory/install` 中的包，ROS 容器不依赖 Agno。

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
| `agent/` | Agno 定义、服务、工具、探索 skill |
| `ros2_ws/src/` | ROS 接口、仿真桥、记忆/任务节点及 Nav2 启动 |
| `assets/` | Webots 世界、公共地图、评分用场景标注 |
| `memory/` | 版本化房间记忆快照 |
| `evaluation/` | 任务、独立答案/评分、预算与运行计划 |
| `clients/`、`scripts/` | API 客户端、部署与仿真启动器 |
| `configs/`、`docker/` | 模型/导航配置与镜像定义 |
| `pyproject.toml`、`uv.lock` | 共用 Python 依赖配置和锁 |

现有详细索引见 [structure.md](structure.md)。`docs/`、`test/`、`tests/`、`results/` 仅留本地，不进入 Git 或 Docker 构建上下文。保留测试集的本地环境可运行 `uv run python -m pytest agent/tests tests clients/tests -q`；全新克隆不包含这些目录。`make test` 面向保留的 Spark 容器，同样需要本地测试文件。测试不能替代物理导航证据。

`.env`、凭据、`.runtime/`、虚拟环境、模型权重、缓存及生成的 ROS 构建产物也被排除。进度和索引中引用的历史运维文档与原始证据是本地材料；不同执行器/世界/快照/profile 版本的开发 smoke 不合并为正式比较结果。

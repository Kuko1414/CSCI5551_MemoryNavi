# Selective Room Memory for Low-Cost Indoor Robot Navigation

当前 Windows 测试入口：[原生 Webots＋Docker ROS/Nav2 与 Agent](docs/NATIVE_DOCKER.md)。相机/雷达/位姿已接通，Agent 工具默认使用 `csci5551-native-ros-1`；启动仿真使用 `scripts/native-stack.ps1`。

CSCI5551 课程项目。核心思想见 [PROJECT_INTENT.md](PROJECT_INTENT.md)，真实状态见 [PROGRESS.md](PROGRESS.md)。

Windows / 本机 WSL 的部署与操作入口见 [LOCAL_WINDOWS.md](docs/LOCAL_WINDOWS.md)。下文的 Spark 容器、模型和历史验证状态来自交接资料，不代表它们正在这台 Windows 电脑上运行。

本机开发仿真已切换到官方 `complete_apartment`，房间、物体坐标、位置图和启动方式见 [公寓说明](docs/COMPLETE_APARTMENT.md)。此场景尚未配置正式实验的语义记忆和评分任务。

Windows 上包含 **Webots＋ROS 2 Humble＋Nav2** 的独立 Docker 构建、启动和实测见 [DOCKER_WINDOWS.md](docs/DOCKER_WINDOWS.md)，使用根目录 `compose.simulation.yaml`，不依赖 Spark 的私有基础镜像。

本工作区提供可运行的 Webots → ROS 2 / Nav2 → JSON 记忆 → 本地 VLM → 实际导航 → 独立评分链路。当前属于开发验证阶段；两模型正式配置、共享预算和 120 次主实验尚未完成冻结。

已完成的物理检查、模型 smoke 和保留失败见 [VALIDATION.md](docs/VALIDATION.md)。若项目已经运行，先用 `make status` 查看状态，不必重复 bootstrap 或 up。

当前客户端入口为 `http://192.168.8.140:8012/v1`，远程通过 Tailscale 子网路由访问，每人独立 key；uv 管理工作区 `.venv`。组员客户端见 [CLIENT_USAGE.md](docs/CLIENT_USAGE.md)，原 Spark 网关管理和凭据交付记录见 [TEAM_API.md](docs/TEAM_API.md)。

## Agno 单 Agent

唯一的 `agent = Agent(...)` 见 [definition.py](agent/definition.py)，当前 `tools=[get_observation, navigate_to, stop, pose_projection, check_occupation, RoomMemoryTools()]`：五个机器人工具和一个 Agno 记忆 Toolkit，由 Toolkit 暴露查询函数。连接根目录 `.env` 指定的 Qwen 服务。项目只使用根目录一份 `pyproject.toml` 和 `uv.lock`，所有命令从项目根目录运行，不需要手动激活虚拟环境。

探索指引见 [indoor-exploration/SKILL.md](agent/skills/indoor-exploration/SKILL.md)，通过 Agno 原生 `Skills` / `LocalSkills` 加载。Agent 在任务匹配时使用 `get_skill_instructions(skill_name="indoor-exploration")` 读取完整方法，组合五个机器人工具进行观察、雷达测距、基于实际位姿的短程导航与结果确认，并通过 query_room_memory 查询已有记忆。该 skill 不包含预设房间坐标、地图答案或执行脚本。可直接发：“使用 indoor-exploration，先查询已有记忆，再探索附近尚未观察的区域，找到一个可辨认的房间后停车并汇报依据。”

运动几何由代码计算：探索使用 `navigate_to(direction="front_right",distance=0.4)`，倒车使用 `navigate_to(direction="back",distance=0.3,linear=0.05)`。工具依据实际位姿、车体轮廓和两级 costmap 计算目标、转向和平移空间，再调用 Nav2；模型无需计算坐标。`check_occupation` 返回计算出的 navigation_options。仍为五个机器人工具，倒车没有单独增加工具。

模型使用 Agno 原生 `OpenAILike`。在根目录 `.env` 中配置自己的 Qwen：`QWEN_BASE_URL` 为 OpenAI 兼容接口地址（含 `/v1`），`QWEN_MODEL` 为服务实际提供的模型 ID，`QWEN_API_KEY` 为该服务密钥。当前 OpenRouter Qwen3.6-35B-A3B 的供应商未支持 `parallel_tool_calls`，实测单独发送 false 仍返回多个调用。因此保留 `request_params={"parallel_tool_calls": False}`，同时使用原生 `stop=["</tool_call>"]`，在当前 Qwen 工具结束标记处停止该轮生成，交回第一个工具结果后继续下一轮。系统 instructions 只保留身份说明；没有模型子类或自定义流过滤。该 stop 标记针对当前 Qwen 接口，供应商解析方式变化时须重新验证，不能视为任意兼容模型的通用执行互斥。`QWEN_TIMEOUT_SECONDS` 仍供原有项目客户端使用，Agno 不再读取。

`definition.py` 不设置 token 上限、温度、重试、超时、思考开关或自定义 HTTP 客户端；禁用并行工具调用是 2026-11-08 用户要求修复探索卡死后的明确变更。流式事件和图片返回仍走 Agno 原生实现。修改定义后需重启服务加载；已中断的旧任务不自动续跑。

Windows 工作区运行：

```powershell
uv sync --locked
uv run python -m agent.service
```

服务入口为 [http://127.0.0.1:7777/docs](http://127.0.0.1:7777/docs)，原生 API 可创建和继续会话。前台运行时按 Ctrl+C 停止。后台启停和文本 CLI：

```powershell
uv run python -m agent.manage start
uv run python -m agent.manage status
uv run python -m agent.manage stop
uv run python -m agent.cli "你好，请介绍一下自己。"
```

后台服务使用同一个 `7777` 端口。若要改为在当前终端运行，先停止后台实例：

```powershell
uv run python -m agent.manage stop
uv run python -m agent.service
```

`WinError 10048` 表示端口已被占用；本项目后台实例运行时，可直接访问上述服务入口。

使用 [AgentOS 网页](https://os.agno.com/) 时，本地实例 Endpoint 为 `http://localhost:7777`，Token 留空。Chrome 若报 `Permission was denied ... loopback address space`，在地址栏左侧“网站设置”中将该网站的“本地网络访问”（Local network access）设为允许，然后刷新网页。服务端已配置官方网页的 CORS 和私网预检；浏览器访问本机的权限须由用户授予。

```text
CSCI5551_MemoryNavi/
├── pyproject.toml / uv.lock     唯一的项目依赖配置与锁
├── README.md                   统一安装和运行说明
├── agent/
│   ├── definition.py           集中定义唯一 Agent
│   ├── config.py               读取根目录配置
│   ├── service.py / manage.py   AgentOS 服务与后台启停
│   ├── cli.py                  文本入口
│   ├── tools/get_observation.py 工具入口与 WSL ROS 采集，集中在一个文件
│   ├── tools/navigate_to.py     相对方向/已知地图点导航、直线后退与速度设置
│   ├── tools/motion_geometry.py 目标、轮廓净空和原生 Nav2 路径计算
│   ├── tools/motion_execution.py 实际经过位置、运行中限速和单次计算回退
│   ├── tools/publish_velocity.py 旧速度进程的停止和退出支持，不再注册给 Agent
│   ├── tools/stop.py            直接关闭底层电机运动并返回停车状态
│   ├── tools/pose_projection.py 读取底层位姿并计算到地图点的距离
│   ├── tools/check_occupation.py 雷达距离和计算出的八方向局部可行目标
│   ├── tools/room_memory.py      RoomMemoryTools；仅启用查询，新增/修改方法已注释
│   ├── skills/indoor-exploration/SKILL.md  现有五个机器人工具的探索与多站任务指引
│   ├── tests/                  Agent 工具测试
│   └── .runtime/               会话、房间记忆、PID 和日志
├── clients/                    Qwen API 客户端
└── ros2_ws/                    ROS 2 执行器
```

Agent ID 为 `memorynavi`，对话接口是表单 POST `/agents/memorynavi/runs`。同一 `session_id` 延续会话，最近四轮文本历史加入上下文，数据保存在 `agent/.runtime/sessions.db`；图片用于当轮观察，不保存到后续会话历史。结构化房间记忆另存 JSON，通过 query_room_memory 跨会话查询。正式实验流程尚未迁入 Agno。

Agent 定义开启 `stream=True`、`stream_events=True`，原生阶段事件包括 `RunStarted`、`ModelRequestStarted`、`ToolCallStarted`、`ToolCallCompleted`、`RunContent` 和最终 `RunCompleted`。阶段事件与模型正文可以在同一轮持续输出；客户端须持续读取整个流。工具仍通过 `return` 交回结果和图片，不改为异步生成器；阶段输出不会设置 `stop_after_tool_call` 或要求用户确认。

```powershell
curl.exe -N http://127.0.0.1:7777/agents/memorynavi/runs `
    -F "message=你好" -F "stream=true" -F "session_id=local-chat"
```

### get_observation

单方向返回一帧；出门前可以用 doorway 完成同一朝向基准的左右观察：

```python
get_observation(direction="front")
get_observation(direction="left")
get_observation(direction="right")
get_observation(direction="doorway")
```

唯一参数 `direction` 支持 `front`、`left`、`right`、`doorway`。前三者请求0°、+60°、-60°，相对本次实际朝向。侧向观察直接由Nav2 Spin执行，没有工具转向预检；返回停稳图像、实际pose/yaw、observation_id及rotation。中止时仍返回当前图像，completed=false，不能当作已转到请求方向。

doorway以同一个起始yaw为基准，先左60°拍照、再转到右60°拍照，最后请求回正；每次根据实际yaw计算剩余转角。返回frames、两张按image_order标记的图像及heading_restored。相机固定在底盘上，应在窄门洞前有转身空间的位置观察；它不在Nav2长路线中自动插入观察停点，也不证明每次旋转都能完成。入口见 [get_observation.py](agent/tools/get_observation.py)，默认通过Docker接入原生Webots配套ROS/Nav2，见 [NATIVE_DOCKER.md](docs/NATIVE_DOCKER.md)。

AgentOS 中可发送“观察左侧”；“观察前方，再观察右侧”需要先调用 `front`，再单独调用 `right`。工具与现有回归测试命令：`uv run python -m pytest agent/tests tests clients/tests -q`。

### navigate_to

```python
navigate_to(direction="front_right", distance=0.4)
navigate_to(direction="back", distance=0.3, linear=0.05)
# 重访已记录的真实地图点时，仍可使用 x/y：
navigate_to(x=6.6, y=2.2, linear=0.15, angular=0.4)
```

探索方向支持front/front_left/left/back_left/back/back_right/right/front_right。按用户最新要求，暂时取消工具层额外的碰撞预检、净空门槛、距离停车和自动回退。代码只从实际位姿计算方向目标，单段最多0.6 m，直接交给Nav2规划执行。check_occupation的候选feasible=null、collision_checked=false表示未做工具层判断，不是不能移动。

当前没有工具层15 cm停车、30 cm降速或22 cm释放条件。Nav2仍使用约35.3×25.1 cm车体轮廓、四周1 cm边距、45 cm障碍代价膨胀，RPP开启碰撞预测；膨胀不是45 cm车身硬禁区。Webots物理碰撞保留。Agno前进临时收紧到达容差至0.03 m/0.05 rad，结束恢复；到达另以真实位置误差≤3 cm判断。

倒车仍整合在navigate_to中：back计算正后方目标，交给Nav2 BackUp，最多0.05 m/s，保持朝向，不先掉头。侧向观察交给Spin转±60°。工具不额外读取costmap或启动距离监督，旧motion_execution和阈值实现保留为暂停原型。当前实现及真实15 cm后退验证见[Nav2直接执行记录](results/nav2_only_tools_20261108/README.md)。

已知(x,y)仍按map米制坐标交给Nav2，不改写起点；默认linear=0.15 m/s、angular=0.4 rad/s，均为正速度上限。兼容reverse=True，后退目标由代码计算。正常导航最终朝向为起点到终点方位角。返回geometry、execution_mode=nav2、tool_collision_checks=false及实际状态/位姿；候选目标不保证实际执行成功。

实现集中在 [navigate_to.py](agent/tools/navigate_to.py)。通过 Humble 标准参数服务临时设置 RPP 控制器和 velocity_smoother 的速度，再提交 `/navigate_to_pose`，使用 Nav2 自带的直接规划/跟踪行为树。收到成功、取消或中止终态并停稳后，返回 `arrived`、`status`（4 成功、5 取消、6 中止）、起点、目标、实际终点、剩余距离与观察编号。正常结束或导航异常均恢复临时速度参数并关闭客户端；Windows 在子进程失败时报告退出码和原始 ROS stderr。沿用现有 120 秒导航等待时间，超时仍按失败处理；`arrived=false` 表示未到达。

`stop(False)` 可在导航期间从底层停车并取消目标。Agent 的移动入口已由此工具替换；原 `publish_velocity.py` 仅保留旧速度进程的停止/退出支持，不再提供给模型。用户自行重启服务后加载新工具。

### stop

```python
stop(False)
# Agent 工具参数：{"enabled": false}
```

实现集中在 [stop.py](agent/tools/stop.py)。先取消旧持续速度发布定时器，再调用底层 `/set_motion_enabled`，传入 `false`。现有 `sim_bridge` 立即关闭运动开关、清空目标速度，并将四个电机速度设为 0；然后取消正在执行的 `/navigate_to_pose` 目标。停车工具自身不发布速度消息，Nav2 的取消清理仍按其原有执行逻辑完成。

停稳后返回 `status`、`motion_enabled`、`pose=[x,y,yaw]`、实测 `velocity={linear,angular}` 和 `observation_id`，不返回图片。`enabled` 对应底层运动开关，停车使用 `false`；后续 `navigate_to` 会重新启用运动。停车工具正常返回，不会结束 Agent 的后续推理或剩余步骤。

### pose_projection

```python
pose_projection(x=5.0, y=5.0)
```

输入为 `map` 坐标系中的米制坐标，不是图像像素。单文件实现见 [pose_projection.py](agent/tools/pose_projection.py)：通过底层 `/observe` 读取当前位姿，计算 `distance_m = hypot(x - robot_x, y - robot_y)`，返回米制平面直线距离、`robot_pose=[x,y,yaw]`、`target=[x,y]`、`frame_id="map"` 和 `observation_id`。当前项目的 `map → odom` 为恒等变换，观察返回的两坐标系位置数值相同。

该工具只读位姿，不移动、转向或停车，不返回图片。距离不包含绕障碍的路径长度，也不判断目标是否可达；机器人正在运动时，返回值对应本次观察的采样位姿。

### check_occupation

```python
check_occupation()
```

无参数。单文件实现见 [check_occupation.py](agent/tools/check_occupation.py)，订阅既有 `/scan` 的下一帧，使用传感器 BEST_EFFORT QoS。将 360° 分为八个 45° 扇区：`front`、`front_left`、`left`、`back_left`、`back`、`back_right`、`right`、`front_right`。角度相对机器人当前朝向，前方为 0°，左侧为 +90°，右侧为 -90°。

每个扇区返回centre_deg和最近激光距离clear_distance_m；open_directions保留至少1 m的原始测距含义，无回波上限12 m。另返回robot_pose、observation_id及八方向navigation_options，由实际pose计算坐标，feasible=null/collision_checked=false，交给Nav2判断可达；不读costmap或计算额外净空门槛。原始测距不等于车体净空。工具不移动、转向或停车。

### room_memory

实现见 [room_memory.py](agent/tools/room_memory.py)。Agent 注册一个原生 Agno `RoomMemoryTools()`，由它暴露 `query_room_memory`。`add_room_memory`、`update_room_memory` 两个方法及其注册项已整段注释保留。记录类型为 `room`、`object`、`connection`，查询无需 action 或 data 参数：

```python
# Agent 调用 Toolkit 暴露的函数
query_room_memory(kind="object", query="冰箱")
query_room_memory(kind="room")  # 已知房间及其中物体
query_room_memory(kind="room", query="kitchen")  # 公寓几何区域及navigation_target
query_room_memory(kind="room", record_id="kitchen")  # 按概览返回的ID获取房间详情
query_room_memory(kind="connection", room_id="kitchen")  # 已记录的几何门口/语义连接
```

现有记录可包含 label、aliases、attributes、observations 等字段；observer_pose 是机器人观察点，不能当作物体坐标。当前新发现仅记录在会话中，Agent 不会新增或修改记忆文件。

查询按名称、别名、描述和属性等记录内容做大小写不敏感的子串匹配，空格分开的关键词须全部命中；没有向量或自动同义词检索。`record_id` 可精确查询；`room_id` 可过滤房间、所属物体和相邻连接。查询只返回本次匹配记录，不自动把全部记忆塞入每次模型请求。

记忆查询不限首次调用。探索skill要求在切换目标房间、开始新检查项目、重访及上下文缺少记录时，再按record_id/room_id定向查询；同一子任务内复用结果，不是每个运动工具前重读整栋地图。semantic_counts.objects为0时用当前相机观察；连接查询同时参考semantic_counts.connections和geometry_map.portal_count，两者均为0时不重复搜索空集合。再次读取历史记录不能代替新的视觉复核。该指引不强制拦截工具调用，真实模型执行频率需在长任务中确认。

查询同时读取 `assets/maps/<layout>.geometry.json` 和已有语义JSON，按同场景的稳定ID合并。语义记录优先读取 `agent/.runtime/room_memory/<layout>.json`，文件不存在时读取该场景CURRENT快照。room记录包含geometry（bounds、navigation_target和已有waypoints）、semantic（已有语义房间或null）、所属objects和相邻connections；顶层navigation_target保留。connection合并几何portals与语义连接，object保留已有属性/证据并附room_geometry。有语义的房间仍提供几何点，没有语义的几何区域也继续可查；ID未对应时不凭名称猜测关联。

navigation_target仍取区域内0.25 m网格最大净空点，已知目标x/y直接交给navigate_to，由Nav2规划跨房间路径。区域是官方地板划分，不必等同功能房间，目标不保证从任意起点可达；几何门口也不证明当前通行状态。查询不从world、物体清单或评分答案补充物体和连接，不创建/修改文件。

返回status、records_source、semantic_source、semantic_counts及geometry_map；后者包含地图来源、坐标系、边界、分辨率和房间/门口/waypoint数量。当前公寓按用户最新要求先用几何：8个几何区域及导航点，语义记录、几何门口和waypoint均为0；semantic=null，物体继续由相机识别。空物体/连接结果表示没有记录，不能解释为不存在。无语义也无地图时为empty_memory；已有语义但关键词未命中为no_match。标签沿用地图英文ID，关键词无匹配时可以空query列出。记忆独立于会话SQLite，ROOM_MEMORY_LAYOUT默认complete_apartment；切图须同步配置并重启Agent。正式task_server的固定快照与三策略过滤不变。

修改工具和 skill 后需重新启动 Agent 加载；此功能不需要重建 ROS 镜像。

room_memory.py仅在宿主Agno环境运行，.dockerignore将其排除出ROS镜像。不要把此同名文件手动复制到/project/agent/tools，否则会遮蔽ROS的room_memory包，表现为缺少agno及其他工具JSON解析错误。修复该打包冲突无需安装Agno或重启Agent，证据见[导入修复记录](results/ros_module_import_20261109/README.md)。

## 当前运行方式

宿主机运行 Webots R2025a；独立 Ubuntu 22.04 / ROS 2 Humble 容器运行控制、导航、记忆和实验脚本。默认 `ROS_DOMAIN_ID=55`、Webots 外部控制器端口 `1235`。已有 MemoryNavi 工作树与容器不作为运行时导入来源。

当前 Spark 已有基础镜像 `memorynavi:humble-uv-20260812` 和 Webots Flatpak。首次安装：

```bash
python3 scripts/bootstrap.py
```

Dockerfile 更新后，重建本项目容器：

```bash
python3 scripts/bootstrap.py --recreate
```

`--recreate` 只处理挂载当前工作区的 `csci5551-room-memory` 容器。该基础镜像是本机依赖；其他机器必须先提供同一基础镜像或另行验证兼容基座，不能把本地 bootstrap 描述为任意机器即用。

启动全部节点：

```bash
make up LAYOUT=layout_a
make status
make sensors
```

切换地图优先复用当前图形进程（避免大型模型常驻时重新分配 OpenGL 上下文）：

```bash
python3 scripts/project.py switch --layout layout_b
```

Webots 使用当前 X11 会话，默认 `DISPLAY=:0`；传感器仍会渲染，主 3D 视图默认关闭渲染并最小化。日志在 `.runtime/`。`make stop` 依据本项目记录的 PID/start identity 停止其 Webots 进程组，并停止专用课程容器。

资源限制与本轮模型服务恢复记录见 [OPERATIONS.md](docs/OPERATIONS.md)。

## 无模型导航与物理验收

```bash
python3 scripts/inside.py ros2 run room_memory navigate pose
python3 scripts/inside.py ros2 run room_memory navigate reset 1 2 0
python3 scripts/inside.py ros2 run room_memory navigate goto 10 2 0 --timeout 90
python3 scripts/qualify.py --layout layout_a --tag my_check
```

上述坐标示例针对 Layout A。`qualify.py` 对当前地图的五个固定目标进行真实几何导航，记录每次成功或失败；这些是执行器资格检查，不是模型实验。

## 真实模型闭环

默认 profile `qwen36_35b` 使用 `http://127.0.0.1:8011/v1`，以 `make model-start` 启动 Spark 优化的 NVFP4 服务：256K 上下文、单请求、固定 4 GiB FP8 KV。启动和验证说明见 [QWEN36_SPARK_DEPLOYMENT.md](docs/QWEN36_SPARK_DEPLOYMENT.md)。Flash 保持停止。允许的模型只有 Qwen3.6-35B-A3B、Qwen3.8-27B、Qwen3.8-Flash-Next；运行时校验基座白名单与服务身份标记。完整 pilot 尚未完成，所有 profile 保持 `formal_ready=false`。

最新状态：默认 35B 服务和独立小组 API 均运行；Flash、旧 LAN 代理及旧 Tailscale Serve 转发已停用。本地候选权重见 [MODEL_INVENTORY.md](docs/MODEL_INVENTORY.md)。

```bash
python3 scripts/inside.py python3 /project/evaluation/run_episode.py \
  --task layout_a_pilot_o02 --mode model --policy selective \
  --run-id my_selective_plant --budget 360
```

策略取值为 `task_only`、`complete`、`selective`。每次必须使用新的 run ID，避免覆盖证据。另一个独立 pilot 为 `layout_a_pilot_o03`；Layout B 对应 `layout_b_pilot_o02`、`layout_b_pilot_o03`。固定测试任务在 `evaluation/tasks.json`，隐藏答案在独立的 `evaluation/answers.json`；在线任务节点从不读取答案。

一次运行生成：

- `results/runs/<run_id>/`：模型输入、原始输出与 usage、图像、导航结果、终态和启动时源码指纹。
- `results/evaluation/<run_id>/`：独立仿真遥测、评分及系统内存采样。
- `results/qualification/`：几何验收汇总。

模型的 `stopped` 只表示模型请求停止；是否成功由 evaluator 独立决定。失败、取消和超时也保留。当前内存采样是全主机统一内存，包括其他进程，不能当作模型专属显存峰值。

## 节点和接口

| 节点 | 主要接口 |
|---|---|
| `sim_bridge` | `/clock`、`/odom`、TF、`/scan_raw`、过滤后 `/scan`、RGB/depth；`/observe`、`/reset_episode`、`/set_motion_enabled` |
| Nav2 | `/navigate_to_pose`，已知地图与真值 TF，无 AMCL/SLAM |
| `memory_server` | `/query_memory`，按固定策略返回有限 JSON |
| `task_server` | `/run_navigation_task`，自然语言指令与受限动作执行 |
| 独立 evaluator | 只读 `/evaluation/telemetry`，不向模型反馈答案 |

完整接口与实验口径见 [RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)，实际目录见 [structure.md](structure.md)。

在工作区查看实际 ROS topic 和相机消息，使用容器入口以继承 ROS 域 55：

```bash
python3 scripts/inside.py ros2 topic list
python3 scripts/inside.py ros2 topic echo /camera/image_raw --qos-reliability best_effort --once --field width
```

相机实际 topic 为 `/camera/image_raw`，深度为 `/camera/depth`；相机和激光使用 BEST_EFFORT。地图和静态 TF 使用 RELIABLE＋TRANSIENT_LOCAL，晚加入的订阅者需使用相应 QoS 读取锁存数据。Webots 主视图默认关闭渲染并最小化，相机传感器仍提供 RGB 图像。导航空闲时 `/plan`、`/cmd_vel` 没有新消息不表示传感器故障。

## 验证与复现边界

```bash
make test
```

纯测试覆盖信息边界、房间检索、原子快照/中断写入、深度接地、地图可达性、激光孤立异常过滤、评分边界、预算计算及模型白名单。物理验收和模型 smoke 的结果单列，不能以单元测试代替导航证据。

基础容器和地图会在开发过程中修正。比较运行前应核对 world SHA、源码指纹、snapshot ID 和 profile；不同开发版本的 smoke 不能直接合并成正式策略结果。报告格式、历史引用纠错和额外规则对照暂缓，见 [IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md)。

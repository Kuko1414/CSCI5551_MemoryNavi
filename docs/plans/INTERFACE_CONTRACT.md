# 第一阶段共同接口契约 v1

日期：2026-11-07（America/Chicago）。状态：**双方实施目标，尚未实现的接口在本文明确标记**。

组员执行 [Plan A：MCP／AI tools／agent](MCP_AI_PLAN.md)，本方执行 [Plan B：ROS 2／仿真](ROS2_SIM_PLAN.md)。本文件是两份计划的唯一接口名称、字段及状态来源；变更字段先更新本文件，并在双方 PR 中说明。既有实现事实见 [structure](../../structure.md)，研究约束见 [PROJECT_INTENT](../../PROJECT_INTENT.md)。

## 1. 分工与运行拓扑

```mermaid
flowchart LR
    A[组员电脑或 Spark 的 Agent Runner] <-->|模型 HTTP| Q[Spark Qwen3.6]
    A <-->|MCP Streamable HTTP| M[Spark ros-mcp-server＋项目工具]
    M <-->|WebSocket| R[Humble rosbridge＋rosapi]
    R <--> E[agent_executor：任务状态／同步观察／记忆／接地]
    E -->|NavigateToPose| N[Nav2]
    N -->|cmd_vel| S[sim_bridge／Webots]
    S -->|观察| E
    S -->|evaluation telemetry| V[独立评分器]
```

| 内容 | 唯一负责人 |
|---|---|
| MCP 服务、MCP 工具、Qwen 原生工具循环、远程 CLI、AI 依赖 | A：组员 |
| ROS 自定义接口、agent_executor、传感器、参数、Nav2、rosbridge／rosapi | B：本方 |
| 六个工具的业务执行逻辑、深度接地、任务状态与终止 | B；A 只封装并调用 |
| 策略与预算配置、模型请求及客户端在线耗时 | A 的 Runner；B 执行固定策略并保存结果 |
| `/run_navigation_task` 本机兼容入口、评分器接入 | B 调用 A 的同一个 Runner |
| 联调与证据 | A 提供模型／MCP 客户端记录；B 提供实际 ROS／仿真记录 |

单个活动任务、单 agent、模型单请求；组员与本方轮流占用机器人。Qwen 负责语义选择，Spark 的代码负责深度、坐标、接近点、Nav2 与停止。

## 2. 连接名称与配置

| 配置项 | 固定默认值 | 状态／负责人 |
|---|---|---|
| `ROS_DOMAIN_ID` | `55` | 已有，B |
| ROS RMW | `rmw_cyclonedds_cpp` | 已有，B |
| Webots 外部控制器端口 | `1235` | 已有，B |
| `ROSBRIDGE_IP` / `ROSBRIDGE_PORT` | `127.0.0.1` / `9095` | 待建，B 提供，A 使用 |
| `MCP_URL` | `http://192.168.8.140:9015/mcp` | 待建，A |
| `QWEN_BASE_URL`（组员） | `http://192.168.8.140:8012/v1` | 已部署 |
| `QWEN_BASE_URL`（Spark 本机） | `http://127.0.0.1:8011/v1` | 已部署 |
| `QWEN_MODEL` | `qwen3.6-35b-a3b` | 已部署；profile=`qwen36_35b` |
| `QWEN_API_KEY` | 各自的已有凭据 | 只放各自 `.env` |

组员通过 GL.iNet 的 Tailscale 子网路由连接 Spark LAN 地址。DDS 与 rosbridge 留在 Spark；组员电脑只需 Python venv、模型 API 和 MCP HTTP。现有 `9000`、`9090` 已占用，不复用。

上游：[robotmcp/ros-mcp-server](https://github.com/robotmcp/ros-mcp-server)，固定起点提交 `476591ac058f58cae810cc775e50b51f8d3d757c`，其包版本为 3.1.2；Humble 的 rosbridge／rosapi 使用官方 2.0.8 系列，实际安装版本写入环境记录。A 使用上游注册函数加项目工具，B 用 launch 同时启动 rosbridge 与 rosapi，并 source 本项目自定义消息工作区。

## 3. 已有 ROS topic／service／action

以下名称保持不变。

| 名称 | ROS 2 类型 | 消费方式 |
|---|---|---|
| `/camera/image_raw` | `sensor_msgs/msg/Image` | `rgb8`，640×480；RGB 查看／同步观察 |
| `/camera/depth` | `sensor_msgs/msg/Image` | `32FC1`，640×480，米制；Spark 几何接地 |
| `/camera/camera_info` | `sensor_msgs/msg/CameraInfo` | 内参与 `camera_optical_frame` |
| `/scan_raw`、`/scan` | `sensor_msgs/msg/LaserScan` | 原始／现有过滤后激光；Nav2 使用后者 |
| `/odom` | `nav_msgs/msg/Odometry` | 真值里程计 |
| `/tf`、`/tf_static` | `tf2_msgs/msg/TFMessage` | 动态／静态坐标变换 |
| `/clock` | `rosgraph_msgs/msg/Clock` | 仿真时钟 |
| `/map` | `nav_msgs/msg/OccupancyGrid` | 已知静态地图 |
| `/cmd_vel_nav`、`/cmd_vel` | `geometry_msgs/msg/Twist` | Nav2 控制器到速度平滑器，再到底盘 |
| `/sim/status` | `std_msgs/msg/String` | layout、episode、world_sha256 |
| `/observe` | `room_memory_interfaces/srv/Observation` | 同帧 RGB、深度、CameraInfo、pose、velocity、episode、observation_id |
| `/query_memory` | `room_memory_interfaces/srv/QueryMemory` | 固定策略的 JSON 记忆视图 |
| `/reset_episode` | `room_memory_interfaces/srv/ResetEpisode` | B 的实验入口复位 |
| `/set_motion_enabled` | `std_srvs/srv/SetBool` | 现有运动启停 |
| `/load_world` | `room_memory_interfaces/srv/LoadWorld` | B 的切图入口 |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | B 的几何执行器调用 |
| `/run_navigation_task` | `room_memory_interfaces/action/RunNavigationTask` | 保留本机实验入口；联调后内部调用 A 的 Runner |

相机／深度／CameraInfo／激光：BEST_EFFORT、VOLATILE。`/map`、`/tf_static`、`/sim/status`：RELIABLE、TRANSIENT_LOCAL。odom、动态 TF、时钟和速度：RELIABLE、VOLATILE。静态数据无需持续刷新；运动输出仅在相关操作时出现。

TF 为 `map → odom → base_link → {lidar_link, camera_optical_frame}`，由 sim_bridge 唯一发布；`map → odom` 恒等。平面位姿用米和弧度。相机为右／下／前，机器人为前／左／上。

`/evaluation/telemetry` 保留给独立评分器，不出现在模型工具、观察上下文或检索结果中。仓库中的 evaluation 答案仅用于评分；A 的 Runner 不加载它们。

## 4. 新增 ROS 接口：B 实现，A 按此调用

所有新接口放在 `room_memory_interfaces` 包，由 `/agent_executor` 节点提供。下列是计划中的 `.srv` 定义，本次文档交付不创建可运行服务。

### `/agent/start_task` — `room_memory_interfaces/srv/AgentStartTask`

```srv
string run_id
string instruction
string policy
string profile
float64 inference_budget_seconds
---
bool accepted
uint64 episode
string message
```

`policy` 为 `task_only`、`complete`、`selective`；`profile` 默认由 Runner 填 `qwen36_35b`。B 建立当前任务、固定策略并复用现有单任务占用。开始任务不 teleport；布局与起点由 B 的复位／实验入口准备。

### `/agent/observe` — `room_memory_interfaces/srv/AgentObserve`

```srv
string run_id
---
bool ready
uint64 episode
uint64 observation_id
string context_json
sensor_msgs/CompressedImage rgb
string message
```

`rgb.format="jpeg"`，640×480，JPEG quality 85；header stamp、frame_id 与原 RGB 一致。B 调用已有 `/observe`，缓存对应深度和内参，并返回同帧上下文。`context_json` 固定使用已有字段：`instruction`、`pose`（`[x,y,yaw]`）、`observation_id`、`memory`、`observation_points`、`visited_waypoints`；增加 `episode`、`snapshot_id` 便于关联。memory 结构与当前 `/query_memory` 一致。

每轮决策只取一份当前观察；模型推理期间保持停止。`approach` 与 `stop` 必须关联此次 observation ID，不能临时换成执行时另取的图像。原始深度不作为模型输入。ready=false 时 Runner 等待后重取，不发模型请求。

### `/agent/execute` — `room_memory_interfaces/srv/AgentExecute`

```srv
string run_id
uint64 observation_id
string tool_call_id
string tool_name
string arguments_json
---
bool accepted
string operation_id
string message
```

六个 `tool_name` 与下一节完全一致；`arguments_json` 只含业务参数，无参数工具传 `{}`。B 提交操作后立即返回 operation ID，运动在 ROS 工作线程／action client 中持续执行。一次只执行一个操作；Runner 等操作结束后才发下一次模型请求。B 复用既有对象视图、几何接地和导航逻辑，不在 A 中复制这些规则。

### `/agent/status` — `room_memory_interfaces/srv/AgentStatus`

```srv
string run_id
string operation_id
---
bool found
string task_status
string operation_status
string result_json
```

operation ID 为空时查询当前任务；否则查询该操作。`task_status` 为 `active`、`stopped`、`failed`、`cancelled`、`budget_exhausted`、`action_limit`。`operation_status` 为 `idle`、`running`、`succeeded`、`failed`、`cancelled`。

`result_json` 至少返回 `reason`、`navigation_seconds`；运动结束增加 `arrived` 和 Nav2 `status`，检索增加 `memory_expanded`，stop 增加 `stop_observation_id`。终态增加 `log_path`、`navigation_attempts`。没有对应值的字段省略，不填虚构结果。操作失败可以返回给模型继续决策，不自动等同整轮失败；沿用既有任务预算与错误处理。

### `/agent/end_task` — `room_memory_interfaces/srv/AgentEndTask`

```srv
string run_id
string status
string reason
string agent_summary_json
---
bool success
string status
string log_path
string message
```

Runner 用此接口完成日志或请求取消／预算结束。空 status 表示保留已有终态；`stopped` 只来自此前执行的模型 `stop`，不能由宿主直接宣告成功。B 执行原有取消 Nav2、零速度、motion disable 逻辑并收尾。`agent_summary_json` 包含 `online_seconds`、`model_calls`、实际 `endpoint`、model identity、模型响应事件（含原始 usage／失败记录）；不含 API key。

## 5. MCP 工具名与 Qwen 工具名

| MCP 名称 | Qwen 可见参数 | 对应 ROS |
|---|---|---|
| `start_task` | 宿主调用，不放入 Qwen tools | `/agent/start_task` |
| `get_observation` | 宿主调用 | `/agent/observe` |
| `navigate` | `object_id: string` | `/agent/execute`，tool_name=`navigate` |
| `explore` | `waypoint_id: string` | `/agent/execute`，tool_name=`explore` |
| `approach` | `bbox: [int,int,int,int]` | `/agent/execute`，tool_name=`approach` |
| `look` | `degrees: -90 / 90 / 180` | `/agent/execute`，tool_name=`look` |
| `retrieve_more` | 无 | `/agent/execute`，tool_name=`retrieve_more` |
| `stop` | 无 | `/agent/execute`，tool_name=`stop` |
| `get_task_status` | 宿主调用 | `/agent/status` |
| `end_task` | 宿主调用 | `/agent/end_task` |

六个业务 MCP 工具额外接收 `run_id`、`observation_id`、`tool_call_id`；Runner 在投影为 Qwen function schema 时去掉这些宿主字段，执行时自动补齐。bbox 顺序为 `[x0,y0,x1,y1]`、整数归一化 0–1000；look 对应角度由 B 转弧度。`navigate` 使用当前视图中的对象 ID，`explore` 使用公共几何点 ID，模型不提供米制运动目标或速度。

`get_observation` 的 MCP 返回为 JSON TextContent 加 JPEG ImageContent。A 解码 CompressedImage 的 rosbridge 数据，生成内存中的 MCP 图像结果；不把 base64 展开为模型文本，也不依赖上游固定图片文件。Qwen 请求中图像为 user `image_url`；`role=tool` 放执行结果 JSON。上游通用 `get_topics`、`subscribe_once`、`call_service`、参数与 action 工具用于开发联调，不自动加入实验模型的六工具目录。

`navigate` 等 MCP 调用只提交操作，立即返回 accepted／operation_id。Runner 每 0.5 秒调用 `get_task_status`，取得最终结果后，再写入对应 `tool_call_id` 的 tool message。这样长导航不占用上游的默认 5 秒短请求等待。

## 6. 统一执行顺序与计时

1. B 准备 layout、起点和 episode；A 调用 `start_task`。
2. A 调用 `get_observation`，使用当前 RGB、允许的 memory 和最近四轮动作结果构建模型请求。
3. Qwen 返回一个原生 tool_call；A 调用同名 MCP 工具，附加本轮上下文 ID。
4. A 轮询操作结果；B 执行 Nav2／检索／停止。运动完成后，下一轮重新获取观察。
5. stop／取消／预算结束后，A 调用 `end_task` 上传汇总，B 写现有格式的 result.json。评分由 B 独立执行。

默认温度 0、`enable_thinking=false`、输出上限 512 token、`tool_choice=required`、`parallel_tool_calls=false`。开发预算 360 秒在线时间、最多 20 次模型请求、单导航 120 秒、总墙钟 600 秒；沿用现有一次格式修复规则。所有策略使用同一模型配置和六工具 schema。

在线成本由 Runner 的单调墙钟记录观察、请求、工具提交／传输及查询开销；等待操作阶段的墙钟扣除 B 返回的实际运动时长后，剩余开销计入在线成本。各阶段互斥计时，不再叠加已经包含的服务内部耗时。缺少完整运动计时时明确标记成本不完整，不猜补。导航时间由 B 的单调墙钟记录；只传 duration，不相减两台电脑的绝对时钟。保留兼容字段 `online_seconds`、`model_calls`、`navigation_attempts`、`wall_seconds`、`stop_observation_id`、`status`、`reason`、`formal_ready=false`。

失败模型请求也写客户端事件；正常结束时通过 end_task 合并到 Spark 的 run 目录。连接中断时本地模型日志与 Spark 执行日志分别保留，恢复后按 run ID 收集，不能把没有终态的任务标为完成。基础设施测试区分 mock、ROS 实测、模型 API 和真实仿真四类。

## 7. 对接完成条件

两个独立完成标准见各自计划。共同交付还需：

- 一条真实链路经过 Qwen → MCP → rosbridge → agent_executor → Nav2 → Webots，并返回新观察和停止帧。
- 组员真实设备经 GL.iNet 完成取图、跨房间导航和取消；Spark 自访 LAN 只算本机验证。
- `layout_a_pilot_o02`、`layout_b_pilot_o02` 分别运行三策略，共六次 smoke，记录全部结果；至少有一条实际跨房间到达并由独立评分器判成功的闭环证据。
- 六工具都完成独立实际调用验证，三策略各能跑到明确终态；语义失败保留，不把接口可用等同研究假设成立。
- 正式 24 次双模型 pilot 与 120 次主矩阵仍为后续工作，本阶段不冻结研究预算。

提交范围是源码、配置模板、小型地图／JSON、proposal 和文档。模型权重、凭据、venv、构建产物与原始结果留在 Git 外。第一阶段仅作必要适配，复用既有执行逻辑，不增加新的防御性、校验性或安全框架。

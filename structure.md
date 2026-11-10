# 工作区与 ROS 接口结构

入口：[PROJECT_INTENT.md](PROJECT_INTENT.md) 解释研究思想，[PROGRESS.md](PROGRESS.md) 记录真实进度，[README.md](README.md) 提供运行命令。当前工程契约见 [RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)。

本文同时列出文件结构和实际 ROS 接口。接口名称、消息类型及主要发布／订阅关系已在 2026-11-07 对照源码与运行中的 ROS 图核对；临时查看工具会增加订阅者，运行频率以实际采样为准。

## 文件结构

```text
CSCI5551_MemoryNavi/
├── CSCI_5551_RoomMemory_Proposal.pdf       保留的原始 proposal
├── PROJECT_INTENT.md / AGENTS.md          核心约束与 AI 必读入口
├── README.md / PROGRESS.md / Makefile     启动、验证与进度
├── agent/                               Agno 单 Agent 应用；五个机器人工具＋一个 RoomMemoryTools Toolkit
│   ├── definition.py / config.py         集中 Agent 定义与配置
│   ├── service.py / manage.py            AgentOS HTTP 服务与后台启停
│   ├── cli.py                           文本 CLI
│   ├── tools/get_observation.py          单方向单帧与出门同基准左右双帧、Nav2 Spin及实际转向反馈
│   ├── tools/navigate_to.py              相对方向/已知地图点导航、计算后退目标、速度设置与终态返回
│   ├── tools/motion_geometry.py          local_target计算相对目标；旧costmap计算保留为暂停原型（不注册为工具）
│   ├── tools/motion_execution.py         已暂停的距离监督/回退原型，当前工具不调用
│   ├── tools/publish_velocity.py         旧速度进程支持与退出清理，不再注册给模型
│   ├── tools/stop.py                     单文件底层停车入口与停稳状态返回
│   ├── tools/pose_projection.py          单文件位姿读取与地图点平面距离计算
│   ├── tools/check_occupation.py         雷达八扇区＋整车扫掠可通距离
│   ├── tools/body_geometry.py            实时雷达的矩形转向/直行扫掠与制动估计
│   ├── tools/room_memory.py              按ID合并几何区域/门口/导航点与已有语义的只读查询；新增、修改注释
│   ├── skills/indoor-exploration/SKILL.md  Agno 原生加载的室内探索、找物与返回指引
│   ├── tests/                           Agent 工具测试
│   └── .runtime/                        会话数据库、room_memory/<layout>.json/.jsonl、PID 和日志（不进 Git）
├── pyproject.toml / uv.lock              唯一的项目配置和依赖锁
├── .venv/                               uv 管理的运行环境；不进 Git
├── .env.example / .env                  公共配置样例 / 本人的私有凭据（不进 Git）
├── clients/                            可独立分发的 Qwen 文本、图像和流式客户端
├── docker/                              Spark Humble/Nav2 与 Windows Webots/Humble/Nav2 镜像和入口
├── compose.simulation.yaml / .dockerignore  Windows Docker 仿真与精简构建上下文
├── compose.native.yaml                  当前原生 Webots＋Docker ROS/Nav2 入口
├── scripts/
│   ├── local-stack.ps1 / room-memory-wsl.sh  Windows 原生 Webots 与 WSL ROS 后台启停
│   ├── native-stack.ps1 / native_controller_forward.py  当前图形仿真启停与无损字节流连接
│   ├── setup-webots-windows.ps1          项目内解压官方 Windows Webots 稳定版
│   ├── local-session.sh                 保持本项目后台运行所需的 WSL 会话
│   ├── bootstrap.py                     环境和 colcon 初始化
│   ├── project.py / inside.py            本项目进程、容器、切图和命令入口
│   ├── model_service.py / check_model_service.py  单 agent 模型容器与真实 API 验收
│   ├── team_api.py                      独立 Tailscale API 代理与两人凭据管理
│   ├── package_client.py                可重复生成和校验组员客户端包
│   ├── generate_worlds.py                两图、几何地图、理想语义记忆生成
│   ├── import_complete_apartment.py      官方公寓接入、实际碰撞地图与物体世界坐标导出
│   ├── configure_nav2.py                 Humble 导航配置生成
│   ├── check_stack.py / check_stop.py / qualify.py
│   └── measure_simulation.py            真实传感器、RTF、观察服务和 Nav2 采样
├── ros2_ws/src/
│   ├── room_memory_interfaces/
│   │   ├── srv/Observation.srv           当前 RGB、深度、相机参数、位姿与帧编号
│   │   ├── srv/QueryMemory.srv           按策略检索房间 JSON 记忆
│   │   ├── srv/ResetEpisode.srv          复位机器人并更新 episode
│   │   ├── srv/LoadWorld.srv             切换 Webots 地图
│   │   └── action/RunNavigationTask.action  语言导航任务、反馈和结果
│   ├── room_memory/
│   │   └── room_memory/
│   │       ├── sim_bridge.py             物理控制、传感器、TF、复位和独立真值发布
│   │       ├── geometry.py               公共几何点、激光过滤、深度接地和接近点
│   │       ├── snapshot.py / memory.py   原子快照、加载校验与三策略过滤
│   │       ├── memory_server.py          ROS 记忆服务
│   │       ├── model.py                  受限本地 VLM 调用与模型白名单
│   │       ├── task_server.py            语言任务闭环、预算、日志与终态
│   │       └── ros_client.py / cli.py    Nav2 和观察的任务侧接口
│   └── room_memory_bringup/              静态地图与 Nav2 启动
├── assets/
│   ├── worlds/                          自包含 layout_a/layout_b.wbt 与官方 complete_apartment（依赖官方 PROTO 资源）
│   ├── scenes/                          离线构造与 evaluator 用场景标注
│   ├── maps/                            PGM/YAML 和去语义的公共几何
│   └── sources.json                     原地图/轮轴数据来源与精确哈希
├── memory/<layout>/snapshot_v1/
│   ├── CURRENT                          原子发布的版本指针
│   └── versions/<digest>/               manifest、topology、rooms/*.json
├── evaluation/
│   ├── tasks.json / answers.json         固定任务与独立答案
│   ├── pilot_tasks.json                 不进入正式集的四个 pilot
│   ├── run_episode.py / scoring.py       独立运行、遥测和重评分逻辑
│   ├── budget.py / plan_matrix.py        预算规则与 120 行计划生成（不自动执行）
│   └── summarize.py                     保留全部开发尝试的汇总
├── configs/                             模型、白名单、Nav2、DDS 与环境版本
├── tests/                               必要的纯逻辑边界验证
├── docs/
│   ├── ENGINEERING_PLAN.md              送审版本参考
│   ├── IMPLEMENTATION_SCOPE.md          用户授权下的实现优先级
│   ├── RUNTIME_CONTRACT.md              当前接口、时序、预算和评分定义
│   ├── OPERATIONS.md / VALIDATION.md    运行管理、恢复记录与证据索引
│   ├── DOCKER_WINDOWS.md               Windows Docker 构建、GPU、操作与实测
│   ├── NATIVE_DOCKER.md                当前近实时仿真、传感器与 Agent 接入
│   ├── QWEN36_SPARK_DEPLOYMENT.md       256K 单请求部署、权重身份与验收
│   ├── TEAM_API.md                     两人连接、venv、远程适配器与验证范围
│   ├── PROJECT_HANDOFF.md              客户端包与项目源码文档包的交付内容
│   ├── CLIENT_HANDOFF_CHECK.md          隔离收包演练、故障修复和测试证据
│   └── reviews/                         保留的 ARS 原始审查材料
├── results/                             原始运行、图像、评分、失败、资源与汇总（不进 Git）
└── .runtime/                            PID、运行日志及私有恢复备份（不进 Git）
```

业务模块可以调用共享几何、记忆和 Nav2，但不能读取 evaluation/answers.json 或订阅评价真值。sim_bridge 的真值出口只供 evaluator；模型输入只由受限观察与记忆视图组成。原 MemoryNavi 工作树仅提供来源参考，没有运行时路径依赖。

构建产物 ros2_ws/build、install、log 不进 Git。图像、原始模型输出和模型权重不进入源码提交。首次迁移留下的旧 snapshot 根文件仅作历史数据；加载器优先解析 CURRENT 并固定到该版本目录。

## 运行环境与节点

ROS 域为 `ROS_DOMAIN_ID=55`，使用 `rmw_cyclonedds_cpp`，配置见 [cyclonedds.xml](configs/cyclonedds.xml)。原 Spark 的宿主 Webots＋`csci5551-room-memory` ROS 容器入口保留；Windows 新入口在 `csci5551-simulation-simulation-1` 中同时运行 Webots 和 ROS 2 Humble/Nav2，控制器使用容器内 TCP `1235`，见 [DOCKER_WINDOWS.md](docs/DOCKER_WINDOWS.md)。工作区 `.venv` 用于 API 客户端和 CPU 实验。

| ROS 节点 | 实现 / 配置 | 职责 |
|---|---|---|
| `/sim_bridge` | [sim_bridge.py](ros2_ws/src/room_memory/room_memory/sim_bridge.py) | 连接 Webots，发布传感器、定位、TF 和状态，接收速度命令，提供观察/复位服务 |
| `/memory_server` | [memory_server.py](ros2_ws/src/room_memory/room_memory/memory_server.py) | 提供 `/query_memory`，返回策略允许的 JSON 记忆 |
| `/task_server` | [task_server.py](ros2_ws/src/room_memory/room_memory/task_server.py) | 接收语言任务，组织观察与记忆，调用模型，执行受限动作 |
| `/task_ros_client` | [ros_client.py](ros2_ws/src/room_memory/room_memory/ros_client.py) | 由任务节点创建；调用观察、记忆与导航接口，发布停止用零速度 |
| `/agno_observation`（按需创建） | [get_observation.py](agent/tools/get_observation.py) | 计算车体转向空间，调用 Nav2 Spin 后取得一帧 RGB，返回实际转角和动作结果 |
| `/agno_navigation`（按需创建） | [navigate_to.py](agent/tools/navigate_to.py) | 相对方向按雷达/整车计算距离，调用Spin/DriveOnHeading/BackUp；已知地图点交给Nav2全局路线；临时速度参数退出还原 |
| `/agno_velocity`（旧速度入口） | [publish_velocity.py](agent/tools/publish_velocity.py) | 保留旧进程的停止与退出支持，当前 Agent 不再注册该速度工具 |
| `/agno_stop`（按需创建） | [stop.py](agent/tools/stop.py) | 直接调用 `/set_motion_enabled` 控制电机开关，通过 `/observe` 返回停稳状态，不发布速度消息 |
| `/agno_pose_projection`（按需创建） | [pose_projection.py](agent/tools/pose_projection.py) | 通过 `/observe` 读取当前位姿，计算到地图米制点的平面直线距离，不发送运动指令 |
| `/agno_occupation`（按需创建） | [check_occupation.py](agent/tools/check_occupation.py) | 订阅 `/scan`，读取轮廓参数和位姿，计算八扇区、整车扫掠距离及理想制动速度，不发送运动指令 |
| `/map_server`、`/lifecycle_manager_map` | [navigation.launch.py](ros2_ws/src/room_memory_bringup/launch/navigation.launch.py) | 发布静态地图并管理地图节点生命周期 |
| `/planner_server`、`/controller_server`、`/bt_navigator` 等 Nav2 节点 | 同一 launch 与 [nav2.yaml](configs/nav2.yaml) | 路径规划、路径跟踪、行为树、速度平滑、恢复行为及生命周期管理 |
| 实验运行与评分节点（按需启动） | [run_episode.py](evaluation/run_episode.py)、[scoring.py](evaluation/scoring.py) | 提交任务、保存遥测、独立判定结果 |

主要调用和数据流如下；图中的 service/action 箭头表示调用方向：

```mermaid
flowchart LR
    W[Webots] --> S[sim_bridge]
    S -->|/scan /odom /tf| N[Nav2]
    N -->|/cmd_vel| S
    R[实验入口 / CLI] -->|/run_navigation_task action| T[task_server]
    T -->|/observe service| S
    T -->|/query_memory service| M[memory_server]
    T -->|/navigate_to_pose action| N
    T -->|HTTP：当前图像与 JSON| Q[Qwen API]
    S -->|/evaluation/telemetry| E[独立评分器]
```

## ROS topics

### 相机、激光、定位与仿真时钟

| Topic | 消息类型 | 发布节点 | 主要使用者 / 内容 |
|---|---|---|---|
| `/camera/image_raw` | `sensor_msgs/msg/Image` | `/sim_bridge` | RGB 图像，640×480、`rgb8`；图像查看工具按需订阅 |
| `/camera/depth` | `sensor_msgs/msg/Image` | `/sim_bridge` | 与 RGB 配准的深度，640×480、`32FC1`，单位米 |
| `/camera/camera_info` | `sensor_msgs/msg/CameraInfo` | `/sim_bridge` | 图像尺寸、相机内参和光学坐标系 |
| `/scan_raw` | `sensor_msgs/msg/LaserScan` | `/sim_bridge` | 原始 360 线激光，用于查看和诊断 |
| `/scan` | `sensor_msgs/msg/LaserScan` | `/sim_bridge` | 三束中值过滤后的激光；局部/全局 costmap 订阅 |
| `/odom` | `nav_msgs/msg/Odometry` | `/sim_bridge` | 真值里程计与速度；`/controller_server`、`/bt_navigator` 订阅 |
| `/clock` | `rosgraph_msgs/msg/Clock` | `/sim_bridge` | 仿真时间；启用 `use_sim_time` 的 Nav2 和任务 I/O 节点订阅 |
| `/tf` | `tf2_msgs/msg/TFMessage` | `/sim_bridge` | 动态 `odom → base_link`；Nav2 的 TF listener 使用 |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | `/sim_bridge` | 固定地图/传感器变换；Nav2 的 TF listener 使用 |

相机、深度、CameraInfo 和激光使用 **BEST_EFFORT / VOLATILE**；`/clock`、`/odom`、`/tf` 使用 **RELIABLE / VOLATILE**；`/tf_static` 使用 **RELIABLE / TRANSIENT_LOCAL**。

当前 world 的基础步长为 32 ms：时钟/里程计/动态 TF 每步发布，名义 31.25 Hz；激光每 3 步发布，名义 10.42 Hz；相机每 5 步更新，名义 6.25 Hz。以上按**仿真时间**计算，不代表订阅端的实际墙钟接收率。2026-11-07 实测 RGB topic 接收约 0.8–1.7 Hz，观察服务可返回完整新帧，详见 [运行记录](PROGRESS.md)。

**任务节点实际通过 `/observe` 服务获取图像、深度、位姿和 observation_id。** 它不需要直接订阅三个相机 topic，所以这些 topic 在没有查看工具时可以显示 `Subscription count: 0`。

### 地图与 costmap

| Topic | 消息类型 | 发布节点 | 主要使用者 / 内容 |
|---|---|---|---|
| `/map` | `nav_msgs/msg/OccupancyGrid` | `/map_server` | 已知静态占据地图；局部/全局 costmap 订阅 |
| `/local_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | `/local_costmap/local_costmap` | 局部代价地图，供查看工具订阅 |
| `/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | `/global_costmap/global_costmap` | 全局代价地图，供查看工具订阅 |
| `/local_costmap/costmap_raw` | `nav2_msgs/msg/Costmap` | `/local_costmap/local_costmap` | `/behavior_server` 订阅 |
| `/global_costmap/costmap_raw` | `nav2_msgs/msg/Costmap` | `/global_costmap/global_costmap` | `/smoother_server` 订阅 |
| `/local_costmap/costmap_updates` | `map_msgs/msg/OccupancyGridUpdate` | `/local_costmap/local_costmap` | 局部地图增量更新，按需使用 |
| `/global_costmap/costmap_updates` | `map_msgs/msg/OccupancyGridUpdate` | `/global_costmap/global_costmap` | 全局地图增量更新，按需使用 |
| `/local_costmap/published_footprint` | `geometry_msgs/msg/PolygonStamped` | `/local_costmap/local_costmap` | 当前机器人轮廓；`/behavior_server` 订阅 |

上述地图及 costmap 数据 topic 使用 **RELIABLE / TRANSIENT_LOCAL**；`published_footprint` 使用 **RELIABLE / VOLATILE**。静态 `/map` 是锁存数据，订阅时收到一次即可使用；不应要求它像相机一样持续刷新。局部和全局 costmap 的更新频率取决于 [nav2.yaml](configs/nav2.yaml)。

### 路径与速度控制

| Topic | 消息类型 | 发布节点 | 订阅者 / 用途 |
|---|---|---|---|
| `/plan` | `nav_msgs/msg/Path` | `/planner_server` | 规划路径的可视化/诊断输出，当前无固定订阅者 |
| `/plan_smoothed` | `nav_msgs/msg/Path` | `/smoother_server` | 平滑路径的可视化/诊断输出，按需使用 |
| `/received_global_plan` | `nav_msgs/msg/Path` | `/controller_server` | 控制器收到的路径，供查看工具使用 |
| `/cmd_vel_nav` | `geometry_msgs/msg/Twist` | `/controller_server`、`/agno_velocity`（旧速度入口） | `/velocity_smoother` 接收路径跟踪或旧速度入口命令；当前 Agno 使用 Nav2 目标导航 |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | `/velocity_smoother`、`/behavior_server`、`/task_ros_client` | `/sim_bridge` 接收最终速度；任务 I/O 也向这里发送零速度 |
| `/cmd_vel_teleop` | `geometry_msgs/msg/Twist` | 外部遥控端（当前无发布者） | `/behavior_server` 的辅助遥控输入 |
| `/speed_limit` | `nav2_msgs/msg/SpeedLimit` | 外部限速端（当前无发布者） | `/controller_server` 的可选限速输入 |

当前路径和速度输出使用 **RELIABLE / VOLATILE**。正常路径跟踪为 `controller_server → /cmd_vel_nav → velocity_smoother → /cmd_vel → sim_bridge`；恢复行为由 `behavior_server` 直接向 `/cmd_vel` 发布。

Nav2 的执行路径通过 action 传递，`/plan` 没有订阅者不表示控制器没有路径。没有执行导航任务时，`/plan`、`/received_global_plan` 和速度 topic 没有新消息属于预期。

### 仿真状态、评价与诊断

| Topic | 消息类型 | 发布节点 | 订阅者 / 用途 |
|---|---|---|---|
| `/sim/status` | `std_msgs/msg/String` | `/sim_bridge` | `/task_server` 订阅；JSON 包含 layout、episode、world_sha256；RELIABLE / TRANSIENT_LOCAL |
| `/evaluation/telemetry` | `std_msgs/msg/String` | `/sim_bridge` | 独立实验评分器按需订阅；JSON 包含位姿、速度、接触、路径长度、实例可见像素等；RELIABLE / VOLATILE |
| `/diagnostics` | `diagnostic_msgs/msg/DiagnosticArray` | 两个 lifecycle manager | 生命周期诊断，按需订阅；RELIABLE / VOLATILE |
| `/behavior_tree_log` | `nav2_msgs/msg/BehaviorTreeLog` | `bt_navigator` 的行为树节点 | 导航行为树运行日志，按任务产生；RELIABLE / VOLATILE |

`/evaluation/telemetry` 的实例真值只进入评分端，不进入模型上下文或检索器。未启动实验评分器时，该 topic 可以没有订阅者。

ROS/Nav2 还会生成 `/rosout`、`/parameter_events`、`/bond`、`/<节点>/transition_event` 及 action 内部通信 topic；完整清单用下方命令查看。本表列出项目主要使用的接口。

## TF 坐标树

```text
map
└── odom                     静态恒等变换，/tf_static
    └── base_link            动态机器人位姿，/tf
        ├── lidar_link       固定激光外参，/tf_static
        └── camera_optical_frame  固定相机外参，/tf_static
```

这些变换均由 `sim_bridge` 发布。当前项目使用已知地图与仿真真值定位。

## ROS services

| Service | 类型 | 服务端 | 调用方 / 请求与返回内容 |
|---|---|---|---|
| `/observe` | `room_memory_interfaces/srv/Observation` | `/sim_bridge` | `/task_ros_client`、传感器查看工具；空请求，返回 ready、episode、observation_id、pose、velocity、RGB、depth、CameraInfo |
| `/query_memory` | `room_memory_interfaces/srv/QueryMemory` | `/memory_server` | `/task_ros_client`；输入 policy/instruction/current_room/offset，返回 context_json、snapshot_id、检索耗时等 |
| `/reset_episode` | `room_memory_interfaces/srv/ResetEpisode` | `/sim_bridge` | 实验入口/CLI；输入 x/y/yaw，返回 success 和新 episode |
| `/load_world` | `room_memory_interfaces/srv/LoadWorld` | `/sim_bridge` | `scripts/load_world.py`；输入 layout，返回 accepted/message |
| `/set_motion_enabled` | `std_srvs/srv/SetBool` | `/sim_bridge` | `/task_ros_client`、Agno 工具；启用运动或直接停止电机 |
| `/local_costmap/clear_entirely_local_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 局部 costmap | 实验复位后清除旧代价信息 |
| `/global_costmap/clear_entirely_global_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 全局 costmap | 实验复位后清除旧代价信息 |
| `/<生命周期节点>/get_state` | `lifecycle_msgs/srv/GetState` | 对应 Nav2 节点 | 获取 active/inactive 等状态，任务 I/O 使用 `/bt_navigator/get_state` |
| `/lifecycle_manager_navigation/is_active` | `std_srvs/srv/Trigger` | `/lifecycle_manager_navigation` | 查询导航生命周期管理状态 |

自定义字段定义见 [srv 目录](ros2_ws/src/room_memory_interfaces/srv)。`/observe` 返回缓存中的当前同步观察；语义记忆由 `/query_memory` 返回 JSON，并没有单独的房间记忆广播 topic。

## ROS actions

| Action | 类型 | 服务端 | 用途 |
|---|---|---|---|
| `/run_navigation_task` | `room_memory_interfaces/action/RunNavigationTask` | `/task_server` | 实验入口提交语言目标、记忆策略、run_id 和预算；反馈阶段/步数，返回状态、日志路径及调用统计 |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | `/bt_navigator` | `/task_ros_client` 提交接地后的 map 坐标目标，`/agno_navigation` 提交用户指定的 map 目标 |
| `/compute_path_to_pose` | `nav2_msgs/action/ComputePathToPose` | `/planner_server` | Nav2 行为树请求路径 |
| `/follow_path` | `nav2_msgs/action/FollowPath` | `/controller_server` | Nav2 行为树请求执行路径 |
| `/smooth_path` | `nav2_msgs/action/SmoothPath` | `/smoother_server` | 按行为树需要平滑路径 |
| `/spin`、`/backup`、`/wait` | `nav2_msgs/action/Spin`、`nav2_msgs/action/BackUp`、`nav2_msgs/action/Wait` | `/behavior_server` | Nav2 旋转、后退、等待；Agent 观察调用 Spin，navigate_to(reverse=True) 调用 BackUp，保留原生碰撞检查 |

启动的 Nav2 还提供 `/navigate_through_poses`、`/compute_path_through_poses`、`/follow_waypoints`、`/drive_on_heading` 和 `/assisted_teleop`。课程任务执行器主要使用 `/navigate_to_pose`；自定义任务字段见 [RunNavigationTask.action](ros2_ws/src/room_memory_interfaces/action/RunNavigationTask.action)。

## 模型 HTTP 接口

`task_server` 通过 [model.py](ros2_ws/src/room_memory/room_memory/model.py) 调用 HTTP API，发送当前 RGB 与 JSON 上下文。Qwen 服务本身不作为 ROS 节点发布 topic。

- Spark 本机模型 API：`http://127.0.0.1:8011/v1`。
- 两人 Tailscale API：`http://100.100.1.71:8012/v1`，使用各自凭据。
- 部署、venv 和组员客户端说明见 [TEAM_API.md](docs/TEAM_API.md)。

## 查看实际 ROS 接口

在工作区使用以下入口，继承容器内的 ROS 域和环境：

```bash
python3 scripts/inside.py ros2 node list
python3 scripts/inside.py ros2 topic list -t
python3 scripts/inside.py ros2 topic info /camera/image_raw -v
python3 scripts/inside.py ros2 topic echo /camera/image_raw --qos-reliability best_effort --once --field width
python3 scripts/inside.py ros2 topic echo /map --qos-durability transient_local --qos-reliability reliable --once --field info
python3 scripts/inside.py ros2 service list -t
python3 scripts/inside.py ros2 action list -t
```

“topic 存在”“有发布者”“有订阅者”“收到当前数据”是不同状态；静态锁存数据、按任务输出和连续传感器流应分别查看。当前运行情况与采样证据以 [PROGRESS.md](PROGRESS.md) 为准。

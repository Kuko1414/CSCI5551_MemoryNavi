# 工作区与 ROS 接口结构

入口：[PROJECT_INTENT.md](PROJECT_INTENT.md) 解释研究思想，[PROGRESS.md](PROGRESS.md) 记录真实进度，[README.md](README.md) 提供运行命令。当前工程契约见 [RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)。

当前默认world为官方R2025a `complete_apartment`；房间、家具及门洞保持原始几何。`assets/worlds/upstream/complete_apartment.wbt`保留原始字节，运行world添加当前机器人。占据图由Webots展开后的实际碰撞几何生成；layout_a/layout_b仅保留为历史回归。

2026-11-08 已加入压缩传感器、相对运动与APF底层；组员负责 [MCP／AI 工具](docs/plans/MCP_AI_PLAN.md)，本方负责 [ROS底层](docs/plans/ROS2_SIM_PLAN.md)。实际字段见 [共同接口 v2](docs/plans/INTERFACE_CONTRACT.md)。旧 /agent/* 服务方案未实施并已替换，当前不创建agent_executor或start_task节点。

2026-11-14新增第二阶段规划：[研究总计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI任务](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估任务](docs/plans/PHASE2_DATA_EVAL_PLAN.md)。用户已选单模型三策略、沿用34cedf3已测研究链路、MCP后置及12＋60次运行。以上仅为计划；公寓语义快照、研究入口扩展及新矩阵尚未实现，下面的main文件／ROS接口表不代表队友分支的运行栈。

以下接口表已对照本轮源码更新；真实运行与验收证据见PROGRESS和VALIDATION。

## 文件结构

```text
CSCI5551_MemoryNavi/
├── CSCI_5551_RoomMemory_Proposal.pdf       保留的原始 proposal
├── PROJECT_INTENT.md / AGENTS.md          核心约束与 AI 必读入口
├── README.md / PROGRESS.md / Makefile     启动、验证与进度
├── .venv/ / requirements*.txt            工作区客户端与 CPU 实验环境；venv 不进 Git
├── .env.example / .env                  公共配置样例 / 本人的私有凭据（不进 Git）
├── clients/                            可独立分发的 Qwen 文本、图像和流式客户端
├── docker/                              独立 Humble/Nav2 镜像与入口
├── deploy/systemd/csci5551-qwen36.service  Qwen 模型的用户级开机服务
├── scripts/
│   ├── bootstrap.py                     环境和 colcon 初始化
│   ├── project.py / inside.py            本项目进程、容器、切图和命令入口
│   ├── model_service.py / check_model_service.py  单 agent 模型容器与真实 API 验收
│   ├── team_api.py                      GL.iNet 路由可达的 LAN API 与两人凭据管理
│   ├── package_client.py                可重复生成和校验组员客户端包
│   ├── import_complete_apartment.py      官方公寓运行副本与来源元数据
│   ├── check_apartment.py                官方公寓真实底层复测
│   ├── generate_worlds.py                历史简化两图、地图与语义记忆生成
│   ├── configure_nav2.py                 Humble 导航配置生成
│   ├── read_rgbd.py / check_infrastructure.py  订阅解码及真实底层验收
│   ├── sim_test_fixture.py                显式测试用动态障碍／scan暂停
│   └── check_stack.py / check_stop.py / qualify.py
├── ros2_ws/src/
│   ├── room_memory_interfaces/
│   │   ├── msg/RelativeGoal.msg          command_id、distance_m、yaw_deg
│   │   ├── srv/Observation.srv           当前 RGB、深度、相机参数、位姿与帧编号
│   │   ├── srv/QueryMemory.srv           按策略检索房间 JSON 记忆
│   │   ├── srv/ResetEpisode.srv          复位机器人并更新 episode
│   │   ├── srv/LoadWorld.srv             切换 Webots 地图
│   │   └── action/RunNavigationTask.action  语言导航任务、反馈和结果
│   ├── room_memory/
│   │   └── room_memory/
│   │       ├── sim_bridge.py             物理控制、传感器、TF、复位和独立真值发布
│   │       ├── rgbd_transport.py          同帧JPEG／毫米PNG和拍摄几何
│   │       ├── relative_motion_controller.py  相对目标到Nav2、机器人状态
│   │       ├── apf_controller.py / apf.py   最终速度、停止与全周APF
│   │       ├── world_map.py              官方场景碰撞几何到Nav2占据图
│   │       ├── geometry.py               公共几何点、激光过滤、深度接地和接近点
│   │       ├── snapshot.py / memory.py   原子快照、加载校验与三策略过滤
│   │       ├── memory_server.py          ROS 记忆服务
│   │       ├── model.py                  受限本地 VLM 调用与模型白名单
│   │       ├── task_server.py            语言任务闭环、预算、日志与终态
│   │       └── ros_client.py / cli.py    Nav2 和观察的任务侧接口
│   └── room_memory_bringup/              静态地图与 Nav2 启动
├── assets/
│   ├── worlds/                          默认complete_apartment及历史layout_a/layout_b
│   │   └── upstream/                    保留未改写的官方R2025a world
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
│   ├── plans/                          两份分工说明及底层共同接口v2
│   ├── ENGINEERING_PLAN.md              送审版本参考
│   ├── IMPLEMENTATION_SCOPE.md          用户授权下的实现优先级
│   ├── RUNTIME_CONTRACT.md              当前接口、时序、预算和评分定义
│   ├── OPERATIONS.md / VALIDATION.md    运行管理、恢复记录与证据索引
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

ROS 域为 `ROS_DOMAIN_ID=55`，使用 `rmw_cyclonedds_cpp`，配置见 [cyclonedds.xml](configs/cyclonedds.xml)。Webots 在宿主运行，外部控制器端口为 `1235`；ROS 2 Humble 节点位于 `csci5551-room-memory` 容器。工作区 `.venv` 用于 API 客户端和 CPU 实验。

| ROS 节点 | 实现 / 配置 | 职责 |
|---|---|---|
| `/sim_bridge` | [sim_bridge.py](ros2_ws/src/room_memory/room_memory/sim_bridge.py) | 连接 Webots，发布传感器、定位、TF 和状态，接收速度命令，提供观察/复位服务 |
| `/memory_server` | [memory_server.py](ros2_ws/src/room_memory/room_memory/memory_server.py) | 提供 `/query_memory`，返回策略允许的 JSON 记忆 |
| `/task_server` | [task_server.py](ros2_ws/src/room_memory/room_memory/task_server.py) | 接收语言任务，组织观察与记忆，调用模型，执行受限动作 |
| `/task_ros_client` | [ros_client.py](ros2_ws/src/room_memory/room_memory/ros_client.py) | 原型任务I/O；通过prepare_motion申请正常运动、通过robot/stop停止 |
| `/relative_motion_controller` | [relative_motion_controller.py](ros2_ws/src/room_memory/room_memory/relative_motion_controller.py) | 相对目标、Nav2 handle、机器人状态，停稳后报告完成 |
| `/apf_controller` | [apf_controller.py](ros2_ws/src/room_memory/room_memory/apf_controller.py) | 唯一最终速度发布者；急停、全周雷达APF及运动许可 |
| `/map_server`、`/lifecycle_manager_map` | [navigation.launch.py](ros2_ws/src/room_memory_bringup/launch/navigation.launch.py) | 发布静态地图并管理地图节点生命周期 |
| `/planner_server`、`/controller_server`、`/bt_navigator` 等 Nav2 节点 | 同一 launch 与 [nav2.yaml](configs/nav2.yaml) | 路径规划、路径跟踪、行为树、速度平滑、恢复行为及生命周期管理 |
| 实验运行与评分节点（按需启动） | [run_episode.py](evaluation/run_episode.py)、[scoring.py](evaluation/scoring.py) | 提交任务、保存遥测、独立判定结果 |

主要调用和数据流如下；图中的 service/action 箭头表示调用方向：

```mermaid
flowchart LR
    W[Webots] --> S[sim_bridge]
    S -->|/scan /odom /tf| N[Nav2]
    C[relative_motion_controller] -->|/navigate_to_pose| N
    N -->|/cmd_vel_nominal| A[apf_controller]
    S -->|/scan /odom /tf| A
    A -->|/cmd_vel| S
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
| `/camera/image_raw/compressed` | `sensor_msgs/msg/CompressedImage` | `/sim_bridge` | 640×480 JPEG，quality85，format=jpeg |
| `/camera/depth/compressed` | `sensor_msgs/msg/CompressedImage` | `/sim_bridge` | 640×480 16位PNG，毫米，0无效，format=png；直接解码 |
| `/camera/frame_info` | `std_msgs/msg/String` | `/sim_bridge` | 同帧ID、时间、内参、采集pose及map到camera变换 |
| `/camera/camera_info` | `sensor_msgs/msg/CameraInfo` | `/sim_bridge` | 图像尺寸、相机内参和光学坐标系 |
| `/scan_raw` | `sensor_msgs/msg/LaserScan` | `/sim_bridge` | 原始 360 线激光，用于查看和诊断 |
| `/scan` | `sensor_msgs/msg/LaserScan` | `/sim_bridge` | 三束中值过滤后的激光；局部/全局 costmap 订阅 |
| `/odom` | `nav_msgs/msg/Odometry` | `/sim_bridge` | 真值里程计与速度；`/controller_server`、`/bt_navigator` 订阅 |
| `/clock` | `rosgraph_msgs/msg/Clock` | `/sim_bridge` | 仿真时间；启用 `use_sim_time` 的 Nav2 和任务 I/O 节点订阅 |
| `/tf` | `tf2_msgs/msg/TFMessage` | `/sim_bridge` | 动态 `odom → base_link`；Nav2 的 TF listener 使用 |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | `/sim_bridge` | 固定地图/传感器变换；Nav2 的 TF listener 使用 |

相机、深度、CameraInfo 和激光使用 **BEST_EFFORT / VOLATILE**；`/clock`、`/odom`、`/tf` 使用 **RELIABLE / VOLATILE**；`/tf_static` 使用 **RELIABLE / TRANSIENT_LOCAL**。

压缩图和frame_info与原始相机topic使用相同BEST_EFFORT QoS。同帧以stamp关联，元数据保存拍摄变换；不改变分辨率或像素映射。

官方world保留16 ms物理步长：时钟/里程计/动态TF名义62.5 Hz；激光每96 ms、相机每160 ms更新，名义10.42 Hz和6.25 Hz。历史简化world为32 ms；代码按物理步长换算采样步数，保持相机／激光周期不变。以上按**仿真时间**计算，不代表订阅端的实际墙钟接收率。2026-11-07 实测 RGB topic 接收约 0.8–1.7 Hz，观察服务可返回完整新帧，详见 [运行记录](PROGRESS.md)。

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
| `/cmd_vel_nav` | `geometry_msgs/msg/Twist` | `/controller_server` | `/velocity_smoother` 接收路径跟踪速度 |
| `/cmd_vel_nominal` | `geometry_msgs/msg/Twist` | `/velocity_smoother`、`/behavior_server`、原型任务停止I/O | `/apf_controller` 接收正常速度 |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | **仅 `/apf_controller`** | `/sim_bridge` 接收最终速度，收发KEEP_LAST深度1 |
| `/robot/relative_goal` | `room_memory_interfaces/msg/RelativeGoal` | 外部客户端 | `/relative_motion_controller`，输入command_id、米制距离、角度 |
| `/cmd_vel_teleop` | `geometry_msgs/msg/Twist` | 外部遥控端（当前无发布者） | `/behavior_server` 的辅助遥控输入 |
| `/speed_limit` | `nav2_msgs/msg/SpeedLimit` | 外部限速端（当前无发布者） | `/controller_server` 的可选限速输入 |

当前路径和速度输出使用 **RELIABLE / VOLATILE**。正常链为 `controller_server → /cmd_vel_nav → velocity_smoother → /cmd_vel_nominal → apf_controller → /cmd_vel → sim_bridge`；behavior_server恢复行为也进入nominal。APF退避在最终节点内部生成，不经过AI工具或Nav2目标。

Nav2 的执行路径通过 action 传递，`/plan` 没有订阅者不表示控制器没有路径。没有执行导航任务时，`/plan`、`/received_global_plan` 和速度 topic 没有新消息属于预期。

### 仿真状态、评价与诊断

| Topic | 消息类型 | 发布节点 | 订阅者 / 用途 |
|---|---|---|---|
| `/sim/status` | `std_msgs/msg/String` | `/sim_bridge` | `/task_server` 订阅；JSON 包含 layout、episode、world_sha256；RELIABLE / TRANSIENT_LOCAL |
| `/evaluation/telemetry` | `std_msgs/msg/String` | `/sim_bridge` | 独立实验评分器按需订阅；JSON 包含位姿、速度、接触、路径长度、实例可见像素等；RELIABLE / VOLATILE |
| `/robot/state` | `std_msgs/msg/String` | `/relative_motion_controller` | 命令状态、当前位姿／速度、最近图像ID和运动许可；RELIABLE / TRANSIENT_LOCAL |
| `/safety/state` | `std_msgs/msg/String` | `/apf_controller` | 模式、最小净空、急停、退避及释放计数；RELIABLE / TRANSIENT_LOCAL |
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
| `/robot/stop` | `std_srvs/srv/SetBool` | `/apf_controller` | false停止正常运动且保留APF；true锁定全部运动 |
| `/set_motion_enabled` | `std_srvs/srv/SetBool` | `/apf_controller` | 显式启停；true解除后等待新命令，不自动恢复旧速度 |
| `/robot/prepare_motion` | `std_srvs/srv/Trigger` | `/apf_controller` | ROS客户端内部申请新动作许可，不能解除急停 |
| `/local_costmap/clear_entirely_local_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 局部 costmap | 实验复位后清除旧代价信息 |
| `/global_costmap/clear_entirely_global_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 全局 costmap | 实验复位后清除旧代价信息 |
| `/<生命周期节点>/get_state` | `lifecycle_msgs/srv/GetState` | 对应 Nav2 节点 | 获取 active/inactive 等状态，任务 I/O 使用 `/bt_navigator/get_state` |
| `/lifecycle_manager_navigation/is_active` | `std_srvs/srv/Trigger` | `/lifecycle_manager_navigation` | 查询导航生命周期管理状态 |

自定义字段定义见 [srv 目录](ros2_ws/src/room_memory_interfaces/srv)。`/observe` 返回缓存中的当前同步观察；语义记忆由 `/query_memory` 返回 JSON，并没有单独的房间记忆广播 topic。

## ROS actions

| Action | 类型 | 服务端 | 用途 |
|---|---|---|---|
| `/run_navigation_task` | `room_memory_interfaces/action/RunNavigationTask` | `/task_server` | 实验入口提交语言目标、记忆策略、run_id 和预算；反馈阶段/步数，返回状态、日志路径及调用统计 |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | `/bt_navigator` | `/task_ros_client` 提交接地后的 map 坐标目标 |
| `/compute_path_to_pose` | `nav2_msgs/action/ComputePathToPose` | `/planner_server` | Nav2 行为树请求路径 |
| `/follow_path` | `nav2_msgs/action/FollowPath` | `/controller_server` | Nav2 行为树请求执行路径 |
| `/smooth_path` | `nav2_msgs/action/SmoothPath` | `/smoother_server` | 按行为树需要平滑路径 |
| `/spin`、`/backup`、`/wait` | `nav2_msgs/action/Spin`、`nav2_msgs/action/BackUp`、`nav2_msgs/action/Wait` | `/behavior_server` | Nav2 旋转、后退、等待等恢复行为 |

启动的 Nav2 还提供 `/navigate_through_poses`、`/compute_path_through_poses`、`/follow_waypoints`、`/drive_on_heading` 和 `/assisted_teleop`。课程任务执行器主要使用 `/navigate_to_pose`；自定义任务字段见 [RunNavigationTask.action](ros2_ws/src/room_memory_interfaces/action/RunNavigationTask.action)。

## 模型 HTTP 接口

`task_server` 通过 [model.py](ros2_ws/src/room_memory/room_memory/model.py) 调用 HTTP API，发送当前 RGB 与 JSON 上下文。Qwen 服务本身不作为 ROS 节点发布 topic。

- Spark 本机模型 API：`http://127.0.0.1:8011/v1`。
- 两人 LAN API：`http://192.168.8.140:8012/v1`，组员通过 GL.iNet 的 Tailscale 子网路由访问，使用各自凭据。
- 模型开机服务：`csci5551-qwen36.service`，通过 `systemctl --user` 管理；模型仍须完成加载后才能响应 API。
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

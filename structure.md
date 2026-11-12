# 工作区与 ROS 接口结构

入口：[PROJECT_INTENT.md](PROJECT_INTENT.md) 解释研究思想，[PROGRESS.md](PROGRESS.md) 记录真实进度，[README.md](README.md) 提供运行命令。当前工程契约见 [RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)。

更新：2026-11-11。本文按当前源码整理模块、入口和 ROS 接口；历史运行图曾于 2026-11-07 核对，最新部署参数与真实任务证据见 PROGRESS。节点表列出可用组件，不表示它们在每种启动方式中都常驻；订阅者和墙钟频率以实际运行状态为准。实际运行环境为 Linux，Windows 仅作开发。

## 文件结构

```text
CSCI5551_MemoryNavi/
├── CSCI_5551_RoomMemory_Proposal.pdf       保留的原始 proposal
├── PROJECT_INTENT.md / AGENTS.md          核心约束与 AI 必读入口
├── README.md / README.zh-CN.md           英文主说明与中文使用步骤、用例
├── PROGRESS.md / structure.md / Makefile 真实进度、模块结构与项目命令
├── main.py                              TASK/INSTRUCTIONS/SKILL_NAMES/default_tools配置，启动即执行
├── agent/                               Agno 单 Agent 应用；五个机器人工具＋一个 RoomMemoryTools Toolkit
│   ├── __init__.py                       导出run_task()/arun_task()供其他Python程序调用
│   ├── definition.py                     create_agent()/default_tools()，按需构造原生Agent/OpenAILike
│   ├── config.py                         读取环境配置、路径和ROOM_MEMORY_LAYOUT
│   ├── runner.py                         无界面同步/异步任务接口，返回完整RunOutput并关闭模型客户端
│   ├── cli.py                            可选连续对话/单次任务入口，支持session_id复用
│   ├── ros_transport.py                  Docker/local/旧WSL子进程入口，Windows隐藏窗口参数按平台启用
│   ├── service.py / manage.py             可选AgentOS HTTP服务与后台启停，main.py不启动它们
│   ├── tools/get_observation.py          单方向单帧与出门同基准左右双帧、Nav2 Spin及实际转向反馈
│   ├── tools/navigate_to.py              相对方向/已知地图点导航、计算后退目标、速度设置与终态返回
│   ├── tools/motion_geometry.py          local_target计算相对目标；旧costmap计算保留为暂停原型（不注册为工具）
│   ├── tools/motion_execution.py         已暂停的距离监督/回退原型，当前工具不调用
│   ├── tools/publish_velocity.py         旧速度进程支持与退出清理，不再注册给模型
│   ├── tools/stop.py                     底层停车与停稳状态；显式finish通过原生Agno机制结束任务
│   ├── tools/pose_projection.py          地图点距离或同帧RGB-D目标框表面测距/接近点
│   ├── tools/observation_geometry.py     相机帧的临时深度/内参/位姿存储，复用ROS几何接地
│   ├── tools/check_occupation.py         雷达八扇区＋整车扫掠可通距离
│   ├── tools/body_geometry.py            实时雷达的矩形转向/直行扫掠与制动估计
│   ├── tools/room_memory.py              按ID合并几何区域/门口/导航点与已有语义的只读查询；新增、修改注释
│   ├── skills/indoor-exploration/SKILL.md  Agno 原生加载的室内探索、找物与返回指引
│   ├── tests/                           Agent 工具测试
│   └── .runtime/                         sessions.db、已有room_memory/<layout>.json/.jsonl、PID和日志；查询不写记忆
├── pyproject.toml / uv.lock              唯一的项目配置和依赖锁
├── .venv/                               uv 管理的运行环境；不进 Git
├── .env.example / .env                  公共配置样例 / 本人的私有凭据（不进 Git）
├── clients/                            可独立分发的 Qwen 文本、图像和流式客户端
├── docker/
│   ├── Dockerfile / entrypoint.sh        Spark ROS/Humble/Nav2容器及ROS环境入口
│   ├── Simulation.Dockerfile            完整Linux Webots R2025a＋ROS/Humble/Nav2及离线资源
│   ├── sim-entrypoint.sh                加载/opt/room_memory/install等容器ROS环境
│   ├── run-simulation.sh                启动Webots/bridge/Nav2，生成并传入Agent派生配置
│   ├── NativeROS.Dockerfile / run-native-ros.sh  Windows原生图形配套ROS容器
│   ├── Qwen36.Dockerfile                独立Qwen3.6推理服务镜像
│   └── Mesa.Dockerfile                  Spark图形依赖镜像
├── compose.simulation.yaml              完整Linux仿真镜像的Windows/WSLg开发启动配置
├── compose.native.yaml                  Windows原生Webots＋Docker ROS/Nav2开发配置
├── .gitignore / .dockerignore            源码提交范围、构建白名单及宿主Toolkit排除项
├── scripts/
│   ├── local-stack.ps1 / room-memory-wsl.sh  Windows 原生 Webots 与 WSL ROS 后台启停
│   ├── native-stack.ps1 / native_controller_forward.py  Windows原生图形启停与无损字节流连接
│   ├── setup-webots-windows.ps1          项目内解压官方 Windows Webots 稳定版
│   ├── local-session.sh                 保持本项目后台运行所需的 WSL 会话
│   ├── bootstrap.py                     环境和 colcon 初始化
│   ├── project.py / inside.py            Spark进程/容器/切图入口；inside.py固定指向csci5551-room-memory
│   ├── load_world.py                     请求已有Webots进程切图
│   ├── model_service.py / check_model_service.py  单 agent 模型容器与真实 API 验收
│   ├── team_api.py                      独立 Tailscale API 代理与两人凭据管理
│   ├── package_client.py                可重复生成和校验组员客户端包
│   ├── generate_worlds.py                两图、几何地图、理想语义记忆生成
│   ├── import_complete_apartment.py      官方公寓接入、实际碰撞地图与物体世界坐标导出
│   ├── configure_nav2.py                 Humble 导航配置生成
│   ├── configure_native_nav2.py          Linux/原生开发共享Agent轮廓规划和原生制动配置
│   ├── native_navigation.launch.py       Nav2行为与路径速度统一经cmd_vel_nav→velocity_smoother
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
│   └── room_memory_bringup/
│       └── launch/navigation.launch.py   静态地图与Nav2启动；nav2_params选择基础/Agent配置路径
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
├── configs/
│   ├── nav2.yaml                         正式执行器基础配置
│   ├── navigate_body.xml                 Agno已知地图目标的每秒重规划行为树
│   ├── nav2_native.yaml                  原生开发生成配置（不进Git）；完整Linux栈生成至/tmp
│   ├── model_allowlist.json / models.json 研究模型白名单与尚未冻结的实验profile
│   ├── qwen36_spark.json                 Spark 35B/256K/单请求部署配置
│   ├── qwen36_verified_weights.json      已核对权重身份
│   ├── team_api.json                     两人API网关公共配置，不含Bearer key
│   └── cyclonedds.xml / *inventory.json  DDS与本地模型/环境盘点
├── tests/                               必要的纯逻辑边界验证
├── docs/
│   ├── ENGINEERING_PLAN.md              送审版本参考
│   ├── IMPLEMENTATION_SCOPE.md          用户授权下的实现优先级
│   ├── RUNTIME_CONTRACT.md              当前接口、时序、预算和评分定义
│   ├── OPERATIONS.md / VALIDATION.md    运行管理、恢复记录与证据索引
│   ├── DOCKER_WINDOWS.md               Windows Docker 构建、GPU、操作与实测
│   ├── NATIVE_DOCKER.md                Windows原生图形开发、传感器与Agent接入
│   ├── QWEN36_SPARK_DEPLOYMENT.md       256K 单请求部署、权重身份与验收
│   ├── TEAM_API.md                     两人连接、venv、远程适配器与验证范围
│   ├── PROJECT_HANDOFF.md              客户端包与项目源码文档包的交付内容
│   ├── CLIENT_HANDOFF_CHECK.md          隔离收包演练、故障修复和测试证据
│   └── reviews/                         保留的 ARS 原始审查材料
├── results/                             原始运行、图像、评分、失败、资源与汇总（不进 Git）
└── .runtime/                            PID、运行日志及私有恢复备份（不进 Git）
```

业务模块可以调用共享几何、记忆和 Nav2，但不能读取 evaluation/answers.json 或订阅评价真值。sim_bridge 的实例可见性等评价出口只供 evaluator；公共真值定位与当前传感器仍供执行器使用。模型不读取隐藏答案、任务最优路线或评价反馈。原 MemoryNavi 工作树仅提供来源参考，没有运行时路径依赖。

构建产物 ros2_ws/build、install、log 不进 Git；容器安装位置可为/opt/room_memory/install。docs/、tests/及各子目录tests/、results/、.runtime/、私有.env、凭据、权重和构建缓存均按现有忽略规则留在本地，目录树不是Git发布清单。首次迁移留下的旧 snapshot 根文件仅作历史数据；加载器优先解析 CURRENT 并固定到该版本目录。

## Agent入口与模块边界

| 入口 / 模块 | 当前职责 |
|---|---|
| [main.py](main.py) | 无参数执行代码里的TASK，位置参数覆盖任务，--session-id复用会话；不读取交互输入或启动聊天窗口 |
| [runner.py](agent/runner.py) | run_task()供同步程序/终端调用；已有事件循环的程序await arun_task()；两者返回非流式RunOutput |
| [definition.py](agent/definition.py) | create_agent()按需构造单Agent；instructions追加身份提示，skill_paths选择目录，skill_names预加载完整正文，tools替换项目工具列表 |
| [indoor-exploration](agent/skills/indoor-exploration/SKILL.md) | Agno原生Skills/LocalSkills加载的探索流程；负责工具使用指引，不包含物体真值或预设任务路线 |
| [ros_transport.py](agent/ros_transport.py) | 将异步工具请求送到Linux系统Python；ROS脚本通过stdin/stdout JSON交换结果，观察工具另将图像交给模型 |
| [room_memory.py](agent/tools/room_memory.py) | 宿主/Agent侧只读Toolkit，只注册query_room_memory；按稳定ID合并公共几何和已有语义JSON，不调用ROS的/query_memory |
| [task_server.py](ros2_ws/src/room_memory/room_memory/task_server.py) | 独立的正式三策略入口，经ROS记忆服务取得策略允许视图；不由main.py启动 |

默认项目工具是get_observation、navigate_to、stop、pose_projection、check_occupation及RoomMemoryTools()。skill访问函数由Agno管理；没有第二个规划Agent、网页窗口或Agno HTTP服务作为脚本任务的前置依赖。cli.py的交互流式入口和service.py/manage.py的HTTP入口保留为可选方式。

相对方向运动由代码根据实际pose和雷达计算，调用Nav2 Spin/DriveOnHeading/BackUp；已知地图目标使用Nav2全局路线。get_observation将同帧RGB、深度、内参和pose保存在ROS运行环境的临时目录/tmp/room-memory/observations/，pose_projection按observation_id测量选定可见表面并返回标框原图/裁图。深度用于代码接地，不直接输入VLM；测量不是物体实例边界真值评分。

stop(finish=True,report=...)在实际停车后通过Agno原生post_hook结束run，task_finished=true表示run结束，不表示目标已完成。左右观察以同一初始yaw请求±60度并回正，是否完成须读取两帧rotation.completed及heading_restored；Nav2中止时取得图像不等于已完成侧向观察。旧motion_execution距离监督、固定净空门槛和自动回退仍暂停，不接入当前工具。

## 运行环境与节点

ROS域为 `ROS_DOMAIN_ID=55`，使用 `rmw_cyclonedds_cpp`，配置见 [cyclonedds.xml](configs/cyclonedds.xml)。Webots使用TCP `1235`连接bridge。运行方式如下：

| 运行方式 | 进程位置与入口 |
|---|---|
| 完整Linux仿真（最近真实复测） | csci5551-simulation-simulation-1内运行Webots、bridge和Nav2；run-simulation.sh启动，不自动启动Agno、memory_server或task_server |
| Linux/Spark宿主＋ROS容器 | 宿主Webots配合csci5551-room-memory，scripts/project.py管理，scripts/inside.py进入固定容器 |
| Windows原生图形开发 | Windows Webots配合csci5551-native-ros-1，通过控制器转发连接，见NATIVE_DOCKER.md；不是Linux部署前提 |

compose.simulation.yaml目前包含Windows Docker Desktop/WSLg图形挂载；镜像内为Linux运行环境，不代表该Compose的图形挂载可直接用于任意Linux宿主。完整仿真镜像中的Agent部分仅包含ROS侧工具脚本，不自动安装完整Agno应用和venv。最近复测另将Agent放在/opt/task-agent及/opt/task-agent-venv，以ROBOT_RUNTIME=local调用系统ROS Python；宿主Agent/API客户端/CPU实验使用工作区.venv。构建与环境说明见 [DOCKER_WINDOWS.md](docs/DOCKER_WINDOWS.md)。

| ROBOT_RUNTIME | 工具启动方式 |
|---|---|
| docker（默认） | docker exec；Linux默认csci5551-room-memory / /usr/local/bin/room-memory-entrypoint，Windows默认csci5551-native-ros-1 / sim-entrypoint.sh；ROBOT_DOCKER_CONTAINER、ROBOT_DOCKER_ENTRYPOINT可覆盖 |
| local | Agent与ROS同处Linux环境，ROBOT_ROS_ENTRYPOINT默认/usr/local/bin/sim-entrypoint.sh，调用/project/agent/tools/下脚本 |
| wsl | Windows旧开发入口，保留兼容 |

ROS镜像必须排除宿主专用agent/tools/room_memory.py，否则会遮蔽已安装的room_memory包；该Toolkit随完整Agent部署到其独立目录。容器ROS包来源为/opt/room_memory/install，不需要安装Agno来解决同名导入。

Agent派生配置由configure_native_nav2.py从configs/nav2.yaml生成。完整Linux启动写至/tmp/room-memory/nav2_agent.yaml，再显式用源码room_memory_bringup/launch/navigation.launch.py的nav2_params参数加载，并选择native_navigation.launch.py。当前派生配置为Smac Lattice、雷达局部obstacle/inflation两层、20Hz行为循环及Spin 0.04–0.4 rad/s；基础正式配置仍独立。构建新镜像和重启旧容器不是同一部署操作，实际节点参数以运行中查询及PROGRESS为准。

| ROS 节点 | 实现 / 配置 | 职责 |
|---|---|---|
| `/sim_bridge` | [sim_bridge.py](ros2_ws/src/room_memory/room_memory/sim_bridge.py) | 连接 Webots，发布传感器、定位、TF 和状态，接收速度命令，提供观察/复位服务 |
| `/memory_server` | [memory_server.py](ros2_ws/src/room_memory/room_memory/memory_server.py) | 提供 `/query_memory`，返回策略允许的 JSON 记忆 |
| `/task_server` | [task_server.py](ros2_ws/src/room_memory/room_memory/task_server.py) | 接收语言任务，组织观察与记忆，调用模型，执行受限动作 |
| `/task_ros_client` | [ros_client.py](ros2_ws/src/room_memory/room_memory/ros_client.py) | 由任务节点创建；调用观察、记忆与导航接口，发布停止用零速度 |
| `/agno_observation`（按需创建） | [get_observation.py](agent/tools/get_observation.py) | Nav2 Spin后取得停稳RGB和实际转角，暂存同帧深度/内参/位姿供目标测距 |
| `/agno_navigation`（按需创建） | [navigate_to.py](agent/tools/navigate_to.py) | 相对方向按雷达/整车计算距离，调用Spin/DriveOnHeading/BackUp；已知地图点交给Nav2全局路线；临时速度参数退出还原 |
| `/agno_velocity`（旧速度入口） | [publish_velocity.py](agent/tools/publish_velocity.py) | 保留旧进程的停止与退出支持，当前 Agent 不再注册该速度工具 |
| `/agno_stop`（按需创建） | [stop.py](agent/tools/stop.py) | 直接调用 `/set_motion_enabled` 控制电机开关，通过 `/observe` 返回停稳状态，不发布速度消息 |
| `/agno_pose_projection`（地图点模式按需创建） | [pose_projection.py](agent/tools/pose_projection.py) | 地图点模式读取当前位姿计算距离；RGB-D模式不创建ROS节点，读取已观察帧测量所选表面并返回接近点/裁图，不发送运动指令 |
| `/agno_occupation`（按需创建） | [check_occupation.py](agent/tools/check_occupation.py) | 订阅 `/scan`，读取轮廓参数和位姿，计算八扇区、整车扫掠距离及理想制动速度，不发送运动指令 |
| `/map_server`、`/lifecycle_manager_map` | [navigation.launch.py](ros2_ws/src/room_memory_bringup/launch/navigation.launch.py) | 发布静态地图并管理地图节点生命周期 |
| `/planner_server`、`/controller_server`、`/bt_navigator`、`/behavior_server`、`/velocity_smoother` 等 Nav2 节点 | 同一launch与基础nav2.yaml或Agent派生配置 | 路径规划、路径跟踪、行为树、速度平滑、恢复行为及生命周期管理 |
| 实验运行与评分节点（按需启动） | [run_episode.py](evaluation/run_episode.py)、[scoring.py](evaluation/scoring.py) | 提交任务、保存遥测、独立判定结果 |

当前Agno脚本入口的调用和数据流如下；记忆Toolkit在Agent进程内读取文件，ROS工具在独立子进程执行：

```mermaid
flowchart LR
    P[main.py / Python调用] --> R[run_task / arun_task]
    R --> A[原生Agno Agent]
    K[提示词 / skill正文] --> A
    A <-->|当前RGB / 工具结果 / HTTP| Q[Qwen兼容API]
    A --> M[RoomMemoryTools只读查询]
    F[公共geometry / 已有语义JSON] --> M
    M --> A
    A --> T[五个机器人工具 / ros_transport]
    T -->|观察 / 雷达 / 电机开关| S[sim_bridge]
    S -->|当前RGB / pose / scan| T
    T -->|Nav2 actions| N[Nav2]
    N -->|速度经平滑器| S
    W[Webots] <--> S
    S -->|评价遥测，仅独立记录| E[实验观察与验收]
```

正式task_server实验流程独立于上面的Agent入口，三策略在其记忆服务和受限动作协议内比较：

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

当前world的基础步长为32 ms：时钟/里程计/动态TF每步发布，名义31.25 Hz；激光每3步更新，名义10.42 Hz；相机每5步更新，名义6.25 Hz。以上按**仿真时间**计算，不代表订阅端墙钟接收率。Agno导航/Spin/直行/倒车按仿真时间等待，ROS服务仍按墙钟；正式task_server默认墙钟预算不因此改变。历史频率和最新RTF证据见 [运行记录](PROGRESS.md)。

**任务节点实际通过 `/observe` 服务获取图像、深度、位姿和 observation_id。** 它不需要直接订阅三个相机 topic，所以这些 topic 在没有查看工具时可以显示 `Subscription count: 0`。

### 地图与 costmap

| Topic | 消息类型 | 发布节点 | 主要使用者 / 内容 |
|---|---|---|---|
| `/map` | `nav_msgs/msg/OccupancyGrid` | `/map_server` | 已知静态占据地图；Agent派生配置仅global_costmap订阅静态层，基础配置另含局部静态层 |
| `/local_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | `/local_costmap/local_costmap` | 局部代价地图，供查看工具订阅 |
| `/global_costmap/costmap` | `nav_msgs/msg/OccupancyGrid` | `/global_costmap/global_costmap` | 全局代价地图，供查看工具订阅 |
| `/local_costmap/costmap_raw` | `nav2_msgs/msg/Costmap` | `/local_costmap/local_costmap` | `/behavior_server` 订阅 |
| `/global_costmap/costmap_raw` | `nav2_msgs/msg/Costmap` | `/global_costmap/global_costmap` | `/smoother_server` 订阅 |
| `/local_costmap/costmap_updates` | `map_msgs/msg/OccupancyGridUpdate` | `/local_costmap/local_costmap` | 局部地图增量更新，按需使用 |
| `/global_costmap/costmap_updates` | `map_msgs/msg/OccupancyGridUpdate` | `/global_costmap/global_costmap` | 全局地图增量更新，按需使用 |
| `/local_costmap/published_footprint` | `geometry_msgs/msg/PolygonStamped` | `/local_costmap/local_costmap` | 当前机器人轮廓；`/behavior_server` 订阅 |

上述地图及costmap数据topic使用 **RELIABLE / TRANSIENT_LOCAL**；published_footprint使用 **RELIABLE / VOLATILE**。静态/map是锁存数据，订阅时收到一次即可使用。Agent局部costmap仅使用实时/scan的obstacle_layer与inflation_layer，global_costmap仍保留静态地图；更新频率来自基础配置及派生覆盖，不能用基础文件推断当前节点已生效的参数。

### 路径与速度控制

| Topic | 消息类型 | 发布节点 | 订阅者 / 用途 |
|---|---|---|---|
| `/plan` | `nav_msgs/msg/Path` | `/planner_server` | 规划路径的可视化/诊断输出，当前无固定订阅者 |
| `/plan_smoothed` | `nav_msgs/msg/Path` | `/smoother_server` | 平滑路径的可视化/诊断输出，按需使用 |
| `/received_global_plan` | `nav_msgs/msg/Path` | `/controller_server` | 控制器收到的路径，供查看工具使用 |
| `/cmd_vel_nav` | `geometry_msgs/msg/Twist` | `/controller_server`、Agent派生启动中的`/behavior_server`；另有旧`/agno_velocity` | `/velocity_smoother`接收路径和Spin/DriveOnHeading/BackUp的速度，当前Agent不注册旧速度入口 |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | `/velocity_smoother`、`/task_ros_client`；基础正式启动另有`/behavior_server` | `/sim_bridge`接收最终速度；任务I/O也向这里发送零速度 |
| `/cmd_vel_teleop` | `geometry_msgs/msg/Twist` | 外部遥控端（当前无发布者） | `/behavior_server` 的辅助遥控输入 |
| `/speed_limit` | `nav2_msgs/msg/SpeedLimit` | 外部限速端（当前无发布者） | `/controller_server` 的可选限速输入 |

当前路径和速度输出使用 **RELIABLE / VOLATILE**。Agent派生启动通过native_navigation.launch.py，将controller_server和behavior_server统一接到 `/cmd_vel_nav → velocity_smoother → /cmd_vel → sim_bridge`。基础正式启动没有该额外launch重映射，behavior_server仍直接发布/cmd_vel。Agno stop本身通过/set_motion_enabled停电机并取消动作，不依赖持续发布零速度。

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
| `/query_memory` | `room_memory_interfaces/srv/QueryMemory` | `/memory_server` | 正式task_ros_client输入policy/instruction/current_room/offset，返回context_json、snapshot_id和检索耗时；Agno Toolkit直接读本地JSON |
| `/reset_episode` | `room_memory_interfaces/srv/ResetEpisode` | `/sim_bridge` | 实验入口/CLI；输入 x/y/yaw，返回 success 和新 episode |
| `/load_world` | `room_memory_interfaces/srv/LoadWorld` | `/sim_bridge` | `scripts/load_world.py`；输入 layout，返回 accepted/message |
| `/set_motion_enabled` | `std_srvs/srv/SetBool` | `/sim_bridge` | `/task_ros_client`、Agno 工具；启用运动或直接停止电机 |
| `/local_costmap/clear_entirely_local_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 局部 costmap | 实验复位后清除旧代价信息 |
| `/global_costmap/clear_entirely_global_costmap` | `nav2_msgs/srv/ClearEntireCostmap` | 全局 costmap | 实验复位后清除旧代价信息 |
| `/<生命周期节点>/get_state` | `lifecycle_msgs/srv/GetState` | 对应 Nav2 节点 | 获取 active/inactive 等状态，任务 I/O 使用 `/bt_navigator/get_state` |
| `/lifecycle_manager_navigation/is_active` | `std_srvs/srv/Trigger` | `/lifecycle_manager_navigation` | 查询导航生命周期管理状态 |

自定义字段定义见 [srv目录](ros2_ws/src/room_memory_interfaces/srv)。/observe返回缓存中的当前同步观察。正式流程语义记忆由/query_memory返回JSON；Agno的query_room_memory直接按ROOM_MEMORY_LAYOUT读取已有语义文件或CURRENT快照，并合并同场景公共geometry.json，查询不创建或修改文件。两种入口均没有单独的房间记忆广播topic。

## ROS actions

| Action | 类型 | 服务端 | 用途 |
|---|---|---|---|
| `/run_navigation_task` | `room_memory_interfaces/action/RunNavigationTask` | `/task_server` | 实验入口提交语言目标、记忆策略、run_id 和预算；反馈阶段/步数，返回状态、日志路径及调用统计 |
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | `/bt_navigator` | `/task_ros_client` 提交接地后的 map 坐标目标，`/agno_navigation` 提交用户指定的 map 目标 |
| `/compute_path_to_pose` | `nav2_msgs/action/ComputePathToPose` | `/planner_server` | Nav2 行为树请求路径 |
| `/follow_path` | `nav2_msgs/action/FollowPath` | `/controller_server` | Nav2 行为树请求执行路径 |
| `/smooth_path` | `nav2_msgs/action/SmoothPath` | `/smoother_server` | 按行为树需要平滑路径 |
| `/spin` | `nav2_msgs/action/Spin` | `/behavior_server` | Agent侧向/doorway观察及局部转向；结果带实际转角和完成状态，保留原生碰撞检查 |
| `/drive_on_heading` | `nav2_msgs/action/DriveOnHeading` | `/behavior_server` | Agno相对方向转向后重新读取雷达/pose，按整车扫掠裁剪距离再直行 |
| `/backup` | `nav2_msgs/action/BackUp` | `/behavior_server` | navigate_to(direction=back)或reverse=True，保持朝向正后方直线倒车 |
| `/wait` | `nav2_msgs/action/Wait` | `/behavior_server` | Nav2原生等待行为 |

启动的Nav2还提供/navigate_through_poses、/compute_path_through_poses、/follow_waypoints和/assisted_teleop。正式课程任务执行器主要使用/navigate_to_pose；自定义任务字段见 [RunNavigationTask.action](ros2_ws/src/room_memory_interfaces/action/RunNavigationTask.action)。Agno stop取消navigate_to_pose、backup、drive_on_heading、spin四种动作，普通停车后可继续，显式finish结束当前run。

## 模型 HTTP 接口

Agno通过definition.py的原生OpenAILike，读取QWEN_MODEL、QWEN_BASE_URL、QWEN_API_KEY调用兼容API；最近开发复测沿用已有OpenRouter qwen/qwen3.6-35b-a3b，不据Spark地址推断当前Agent endpoint。正式task_server通过 [model.py](ros2_ws/src/room_memory/room_memory/model.py)调用其配置profile的HTTP API，发送当前RGB与允许的JSON上下文。Qwen服务本身不作为ROS节点发布topic。

- Spark 本机模型 API：`http://127.0.0.1:8011/v1`。
- 两人 Tailscale API：`http://100.100.1.71:8012/v1`，使用各自凭据。
- 部署、venv 和组员客户端说明见 [TEAM_API.md](docs/TEAM_API.md)。

## 查看实际 ROS 接口

最近完整Linux仿真容器使用以下只读入口，继承其ROS域和安装环境：

```bash
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 node list
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 topic list -t
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 topic info /camera/image_raw -v
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 topic echo /camera/image_raw --qos-reliability best_effort --once --field width
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 topic echo /map --qos-durability transient_local --qos-reliability reliable --once --field info
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 service list -t
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 action list -t
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /local_costmap/local_costmap plugins
docker exec csci5551-simulation-simulation-1 /usr/local/bin/sim-entrypoint.sh ros2 param get /behavior_server min_rotational_vel
```

Spark的csci5551-room-memory容器继续使用 `python3 scripts/inside.py ros2 ...`。inside.py固定容器名，不读取Agent的ROBOT_DOCKER_CONTAINER覆盖项，不能拿它查询完整仿真容器。

“topic 存在”“有发布者”“有订阅者”“收到当前数据”是不同状态；静态锁存数据、按任务输出和连续传感器流应分别查看。当前运行情况与采样证据以 [PROGRESS.md](PROGRESS.md) 为准。

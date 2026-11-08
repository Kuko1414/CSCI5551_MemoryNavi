# Plan B：本方负责 ROS 2 基础接口与仿真

日期：2026-11-07（America/Chicago）。状态：待实施；现有底层能力与新增接口分别验收。

先读 [共同接口契约 v1](INTERFACE_CONTRACT.md)，组员任务见 [Plan A](MCP_AI_PLAN.md)。本方交付可供 agent 使用的实际机器人能力，组员交付模型和 MCP 调用链。

## 1. 交付目标和负责范围

在现有 Webots＋Humble＋Nav2 原型上，提供稳定命名的传感器、参数、几何执行与任务服务。组员只需发送对象 ID、观察点 ID 或当前图像 bbox，就能取得实际执行结果。

复用已有 sim_bridge、Geometry、MemoryStore、RosClient、观察服务与评分器。当前历史证据包括两图共十个几何目标；本次计划落地时重新记录实际运行情况。课程 ROS 容器当前停止，Qwen 服务已恢复，不能把保存图像的 API 测试作为实时仿真验收。

本方负责所有 ROS 包及新增 `.srv`、agent_executor 节点、仿真参数、rosbridge／rosapi、Nav2、底层 cmd_vel 联调、生命周期、复位、日志与本机实验兼容入口。保持三个现有 ROS 包，不另建一套 ROS 工作区。

## 2. 文件边界与开发顺序

建议分支：`feat/ros2-infra`，从共享 main 建立。

| 路径 | B 的交付内容 |
|---|---|
| `ros2_ws/src/room_memory_interfaces/` | 共同契约中的五个 Agent*.srv |
| `ros2_ws/src/room_memory/` | agent_executor、共享执行逻辑、task_server 兼容包装 |
| `ros2_ws/src/room_memory_bringup/` | 统一参数与 rosbridge launch |
| `configs/ros_runtime.yaml`、`configs/rosbridge.yaml` | 新增参数配置及桥接地址 |
| `configs/nav2.yaml`、`scripts/configure_nav2.py` | 运行参数与生成来源同步 |
| `docker/`、`scripts/project.py`、`Makefile` | ROS 依赖、启动顺序、最终联调入口 |
| `evaluation/`、相关 ROS 测试与文档 | 兼容评分、真实验收记录 |

A 的 `agent/`、`mcp_server/`、AI 依赖由组员维护。双方共享契约先合并；B 先提供五服务和一个确定性工具调用示例，A 即可并行接入。最终 README、PROGRESS、structure 和入口命令由 B 集中整合。

### B1：恢复仿真与基础数据

沿用域 55、Webots 1235、CycloneDDS 和真值定位。恢复课程容器及 Webots；能复用当前 Webots 时使用既有切图方式。确认相机实际产出、深度单位、内参、odom、TF、地图、Nav2 lifecycle active。

以共同契约的 topic 表作为交接清单，记录名字、类型、QoS、发布节点、帧名、仿真周期及实测墙钟接收率。RGB／depth／CameraInfo 继续使用同一采样；depth 保持 `32FC1`，不改为预览用灰度图。

### B2：整理 ROS 参数

| 参数组 | 沿用默认值／处理 |
|---|---|
| 节点启动 | project_root、layout、profile、use_sim_time；统一 launch 传参 |
| 相机与外参 | 640×480、FOV 1.4、相对 base_link `[0.12,0,0.5]`；与 world 同源 |
| 仿真采样 | 32 ms 步长，相机每 5 步、激光每 3 步 |
| TF | map→odom 恒等，odom→base_link 动态，固定传感器外参 |
| Nav2 | 控制器 15 Hz、平滑器 20 Hz、目标线速度 0.25 m/s |
| 速度 | `[-0.25,0.30]` m/s、角速度 ±0.8 rad/s；沿用现有停止与超时逻辑 |
| 地图 | 0.05 m 分辨率、0.24 m 机器人半径、0.45 m 膨胀半径 |

节点可配置项写入 ros_runtime.yaml；world 决定的物理参数仍由 world／生成器提供，不能只改 ROS 参数制造不同步。Nav2 的生成脚本与输出配置一起修改，避免 bootstrap 覆盖。启动时参数用重启应用；参数读写走 ROS 2 节点服务。第一阶段不新增通用热更新框架。

### B3：提供 rosbridge 与 rosapi

在现有 ROS 镜像安装 Humble 官方 rosbridge／rosapi 2.0.8 系列；记录实际包版本。统一 launch 启动两个节点，加载 `/project/ros2_ws/install/setup.bash`，监听 `127.0.0.1:9095`。项目自定义消息和五个新服务必须能被 rosapi 发现和解析。

验证传感器 BEST_EFFORT 订阅及地图／静态 TF 锁存读取。参数联调使用节点的 list/get/describe/set_parameters 服务。B 提供 rosbridge，不另起 MCP；MCP 由 A 在 9015 部署。

### B4：实现五个任务服务与工具执行

新建 `/agent_executor`，实现共同契约的 start_task、observe、execute、status、end_task。将 task_server 中的观察／记忆／接地／运动逻辑提取成共享执行对象，复用现有算法。

- start_task 固定 instruction、policy、profile、run ID、预算和 episode，沿用单任务占用。
- observe 调用 `/observe`，缓存当前深度、内参、位姿和观察 ID；构造三策略上下文及 quality 85 JPEG。
- navigate 使用当前视图 object_id 生成接近点；explore 使用公共 waypoint_id；approach 用同帧 bbox 深度接地；look 复用 Nav2 朝向目标。
- retrieve_more 只推进 selective 的既有检索 offset；stop 保存模型所见帧的 observation ID。
- execute 返回 operation ID，异步执行保留在 ROS；status 返回真实操作结果，记录实际运动秒数。
- end_task 复用取消目标、零速度和关闭 motion latch，接收 A 的模型汇总并写 result.json。

继续使用 `controller_server → /cmd_vel_nav → velocity_smoother → /cmd_vel → sim_bridge`。开发者的直接 cmd_vel 测试在无导航任务时执行；实验中的模型工具不提供电机速度或世界坐标。

### B5：接回本机实验入口并交付

A 的 Runner API 可用后，将既有 `/run_navigation_task` 内部循环替换为调用同一个 `agent.runner.run_task`，转发反馈和取消；ROS 包装及其 MCP 客户端依赖位于 ROS 容器，组员独立 CLI 仍使用自己的 `.venv`。现有 action 字段与 evaluation/run_episode.py 的入口保持兼容。

最终启动顺序：仿真／sim_bridge → Nav2／memory／agent_executor → rosbridge／rosapi → A 的 MCP 服务 → Runner。B 整合 `make mcp-start`、`make mcp-stop`、`make mcp-status` 与原有 make up／status，记录每个入口实际启动的组件。第一阶段只提供开发启动管理，不新增开机自动运行机器人任务。

## 3. B 独立完成标准

| ID | 必须可展示的证据 | 通过标准 |
|---|---|---|
| B-01 | 两图加载、传感器样本与 TF 树 | 当前数据可读；RGB／深度／位姿同帧；坐标单位正确 |
| B-02 | 参数文件与节点查询结果 | 参数来源明确；重启后读回一致；Nav2 生成流程不覆盖预期值 |
| B-03 | 开发用前进／转向／停止及 odom | 有实际运动与停止；cmd_vel 类型和速度链路一致 |
| B-04 | 两图各五个几何目标的真实记录 | 复用既有 qualify 流程，完成十目标执行器检查，失败保留 |
| B-05 | rosapi 服务、topic／service／action 列表 | 五个新服务和自定义类型可经 rosbridge 使用 |
| B-06 | 无模型的六工具逐项执行记录 | 导航／观察／接地／检索／停止能返回实际结果；异步状态可查询 |
| B-07 | 取消、复位、新 episode、下一任务 | 现有停止与复位行为可复用；新观察和终态可关联 |
| B-08 | Spark run 目录与独立评分 | result.json 兼容旧字段；模型 stop 与独立成功评分分别记录 |
| B-09 | 组员可用的交接摘要 | 指明提交 SHA、启动方式、layout／episode、端口、消息类型与证据路径 |

B 的“基础设施完成”要求 B-01～B-09 全部有实际证据，且至少一条跨房间工具导航完成到达与停止。B-04 的失败如实记录并区分环境、接口或执行问题；十目标未全部通过时保持“基础已接通、完整几何验收未通过”。不等待模型语义表现来证明基础 topic／service 是否可用。

代码改变后运行现有相关测试；额外测试只覆盖新增消息转换、任务生命周期、同步观察关联和取消。文档变更只检查链接和约束一致性。原始证据放 `results/infrastructure/<run_id>/ros/`，Git 只保留简短摘要与复现命令。

## 4. 联调顺序与完成边界

1. **契约先交接**：双方以共同接口名称开发，B 合入五个 srv 定义，A 据此封装工具。
2. **ROS 先交接**：B 给出无模型的取图、execute／status／end_task 示例及当前布局；A 接真实 MCP。
3. **本机闭环**：用 Qwen3.6 执行至少一条跨房间任务，检查模型调用、MCP、ROS 和评分能按 run ID 对齐。
4. **远程闭环**：组员实际电脑运行同一 Runner，完成取图、跨房间导航和取消。
5. **六次 smoke**：两图 plant pilot × 三策略，保留每次终态与独立评分；核对三策略共用执行器和六工具，仅 memory 视图不同。

联合完成标准以共同契约为准。整个第一阶段完成后，才能把 MCP 原生工具链标为可用；后续仍需正式两模型 pilot、预算冻结与主实验。B 不修改原 proposal，不把本阶段 smoke 写成正式研究结论。

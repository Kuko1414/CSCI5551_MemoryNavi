# Selective Room Memory for Low-Cost Indoor Robot Navigation

CSCI5551 课程项目。核心思想见 [PROJECT_INTENT.md](PROJECT_INTENT.md)，真实状态见 [PROGRESS.md](PROGRESS.md)。

源码仓库：[Kuko1414/CSCI5551_MemoryNavi](https://github.com/Kuko1414/CSCI5551_MemoryNavi)（私有，主分支 main）。当前分工：

| 负责人 | 交付 |
|---|---|
| 本方 | [ROS 底层](docs/plans/ROS2_SIM_PLAN.md)：压缩图像与拍摄几何、相对目标 controller、普通／紧急停止、全周 APF |
| 组员 | [MCP／AI 工具](docs/plans/MCP_AI_PLAN.md)：start_task、prompt／skill／tools、环视、点投影、空旷区域分析与任务状态 |

当前默认场景是 **官方 Webots R2025a complete_apartment**，完整房间、家具和门洞保留。原始来源在 `assets/worlds/upstream/`，运行版本只加入当前机器人、轮胎接触参数和资源URL解析。简化 layout_a/layout_b 仅保留历史开发与回归用途。

实际 topic、消息和编码见 [共同接口 v2](docs/plans/INTERFACE_CONTRACT.md)。旧 `/agent/*` 任务服务计划已替换，未创建这组服务。底层可独立运行，不依赖队友的 AI 循环。

```bash
make robot-up
python3 scripts/inside.py python3 /project/scripts/read_rgbd.py
python3 scripts/inside.py ros2 topic echo /robot/state --once
```

相对目标输入是米／度：`distance_m=0` 可原地转向，组合命令先确定相对方向再生成该方向的目标点。示例：

```bash
python3 scripts/inside.py ros2 topic pub --once /robot/relative_goal \
  room_memory_interfaces/msg/RelativeGoal "{command_id: demo_turn, distance_m: 0.0, yaw_deg: 60.0}"
python3 scripts/inside.py ros2 service call /robot/stop std_srvs/srv/SetBool "{data: false}"
```

`/robot/stop` 的 true 是锁定急停，连 APF 一起零速；显式调用 `/set_motion_enabled` 的 true 后，仍需发送新目标。普通停止保留自动 APF 能力。`/safety/state` 中的 motion_allowed 和 `/robot/state` 的命令终态供队友对接。

压缩 RGB/depth 均保持640×480；深度为可直接解码的毫米16位PNG，0表示无效，格式不是compressedDepth专用封包。同帧 CameraInfo 与拍摄时变换在 `/camera/frame_info` 中关联。实际测试记录见 [VALIDATION](docs/VALIDATION.md)。

官方场景默认只启动ROS底层；`make up` 在该场景下也不启动旧记忆任务节点。完整公寓的语义记忆与评分任务尚待适配，下文模型示例仅用于明确选择 layout_a/layout_b 的历史原型。

本工作区保留历史简化地图的 Webots → ROS 2 / Nav2 → JSON 记忆 → 本地 VLM → 实际导航 → 独立评分链路；当前默认官方地图使用新ROS底层。当前属于开发验证阶段；两模型正式配置、共享预算和 120 次主实验尚未完成冻结。

已完成的物理检查、模型 smoke 和保留失败按地图分别记录，见 [VALIDATION.md](docs/VALIDATION.md)。若项目已经运行，先用 `make status` 查看状态，不必重复 bootstrap 或 up。

两人协作入口已配置：经 GL.iNet 的 Tailscale 子网路由访问 Spark LAN API `http://192.168.8.140:8012/v1`，每人独立 key；工作区 `.venv` 运行客户端与 CPU 实验。组员从 [clients/README.md](clients/README.md) 开始，所有者的管理和凭据交付步骤见 [TEAM_API.md](docs/TEAM_API.md)。

## 当前运行方式

宿主机运行 Webots R2025a；独立 Ubuntu 22.04 / ROS 2 Humble 容器运行控制、导航、记忆和实验脚本。默认 `ROS_DOMAIN_ID=55`、Webots 外部控制器端口 `1235`。首次启动官方公寓时，sim_bridge从实际碰撞几何导出0.05m占据图，完成后再启动Nav2。已有 MemoryNavi 工作树与容器不作为运行时导入来源。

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
make robot-up
make status
make sensors
```

切换地图优先复用当前图形进程（避免大型模型常驻时重新分配 OpenGL 上下文）：

```bash
python3 scripts/project.py switch --layout complete_apartment --robot-only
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

上述坐标示例仅针对显式加载的历史 Layout A，不能直接在官方公寓使用。官方初始位置为 `[-8.5,-4.5,0]`，可先使用 `/robot/relative_goal` 的原地60°转向或小距离目标。`qualify.py` 对当前地图的五个固定目标进行真实几何导航，记录每次成功或失败；这些是执行器资格检查，不是模型实验。

## 真实模型闭环

默认 profile `qwen36_35b` 使用 `http://127.0.0.1:8011/v1`，以 `make model-start` 启动 Spark 优化的 NVFP4 服务：256K 上下文、单请求、固定 4 GiB FP8 KV。启动和验证说明见 [QWEN36_SPARK_DEPLOYMENT.md](docs/QWEN36_SPARK_DEPLOYMENT.md)。Flash 保持停止。允许的模型只有 Qwen3.6-35B-A3B、Qwen3.8-27B、Qwen3.8-Flash-Next；运行时校验基座白名单与服务身份标记。完整 pilot 尚未完成，所有 profile 保持 `formal_ready=false`。

最新状态：2026-11-07 驱动恢复后，35B systemd 开机服务运行正常，本机模型验收及 192.168.8.140:8012 的成员 API 图文复测通过。课程底层运行状态见 PROGRESS；Flash 继续停用。本地候选权重见 [MODEL_INVENTORY.md](docs/MODEL_INVENTORY.md)，服务管理见 [部署说明](docs/QWEN36_SPARK_DEPLOYMENT.md)。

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
| `task_server` | `/run_navigation_task`，保留的原型语言任务入口 |
| `relative_motion_controller` | `/robot/relative_goal`、`/robot/state`，相对目标与执行反馈 |
| `apf_controller` | 唯一 `/cmd_vel`、`/robot/stop`、`/safety/state`、运动许可 |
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


## 官方公寓复测

```bash
python3 scripts/inside.py python3 /project/scripts/check_apartment.py \
  --output /project/results/complete_apartment/<新的运行名>
```

该检查在真实官方家具附近验证传感器、相对移动、APF和急停，不注入额外障碍。门保留官方默认状态；跨门任务、语义记忆与正式评分需要后续适配，旧简化地图成绩不迁移为官方地图成绩。

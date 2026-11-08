# Selective Room Memory for Low-Cost Indoor Robot Navigation

CSCI5551 课程项目。核心思想见 [PROJECT_INTENT.md](PROJECT_INTENT.md)，真实状态见 [PROGRESS.md](PROGRESS.md)。

源码仓库：[Kuko1414/CSCI5551_MemoryNavi](https://github.com/Kuko1414/CSCI5551_MemoryNavi)（私有，主分支 main）。第一阶段按两人分工实施：

| 负责人 | 开发计划 | 完成标准 |
|---|---|---|
| 组员 | [Plan A：MCP／AI tools／Qwen agent](docs/plans/MCP_AI_PLAN.md) | 十个 MCP 封装、六个模型工具、原生调用循环、实际 ROS 接入与远程客户端证据 |
| 本方 | [Plan B：ROS 2／仿真基础设施](docs/plans/ROS2_SIM_PLAN.md) | 同步传感器、参数、五个任务服务、几何／Nav2 执行、真实运动与停止证据 |

双方统一遵循 [共同接口契约 v1](docs/plans/INTERFACE_CONTRACT.md)。其中 `/agent/*` 和 MCP `9015` 是待实现接口；下文仍描述当前已实现的直接 ROS 原型。计划文档已交付不表示基础设施已验收。

本工作区提供可运行的 Webots → ROS 2 / Nav2 → JSON 记忆 → 本地 VLM → 实际导航 → 独立评分链路。当前属于开发验证阶段；两模型正式配置、共享预算和 120 次主实验尚未完成冻结。

已完成的物理检查、模型 smoke 和保留失败见 [VALIDATION.md](docs/VALIDATION.md)。若项目已经运行，先用 `make status` 查看状态，不必重复 bootstrap 或 up。

两人协作入口已配置：经 GL.iNet 的 Tailscale 子网路由访问 Spark LAN API `http://192.168.8.140:8012/v1`，每人独立 key；工作区 `.venv` 运行客户端与 CPU 实验。组员从 [clients/README.md](clients/README.md) 开始，所有者的管理和凭据交付步骤见 [TEAM_API.md](docs/TEAM_API.md)。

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

最新状态：2026-11-07 驱动恢复后，35B systemd 开机服务运行正常，本机模型验收及 192.168.8.140:8012 的成员 API 图文复测通过。课程 ROS 容器当前停止，Flash 继续停用。本地候选权重见 [MODEL_INVENTORY.md](docs/MODEL_INVENTORY.md)，服务管理见 [部署说明](docs/QWEN36_SPARK_DEPLOYMENT.md)。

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

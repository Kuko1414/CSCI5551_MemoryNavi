# 项目进度

更新：2026-11-06（America/Chicago）。本表区分可运行原型、开发验证和正式研究结果。

## 当前状态

基础闭环已实现并实测：Webots → ROS 2 / Nav2 → 按房间 JSON 记忆 → 本地 VLM → 物理导航 → 独立评分。当前 Layout B 的项目服务和原 Flash-Next API 均在运行，机器人已停止。

两张地图共 10 个固定目标通过几何导航、实例可见性、距离、静止和零接触检查。三种记忆策略都有实际模型运行，Task-only 的图像框接地也已成功。当前仅使用 Flash-Next 做开发 smoke；双模型 pilot、预算冻结及 120 次主实验尚未执行。

## 任务表

| ID | 任务 | 状态 | 证据/剩余工作 |
|---|---|---|---|
| D01 | 固化项目思想和用户约束 | 完成 | PROJECT_INTENT.md、AGENTS.md |
| D02 | 三款模型白名单 | 已实现运行时基本校验 | configs/model_allowlist.json；正式权重 manifest 仍待完成 |
| D03 | 工作区结构与运行入口 | 完成 | structure.md、README.md、Makefile、scripts/ |
| R01 | ARS 五席位审查 | 完成：Major Revision | docs/reviews/；保留原始材料 |
| R02 | 落实影响闭环和实验的修订 | 核心接口已落地 | docs/IMPLEMENTATION_SCOPE.md、RUNTIME_CONTRACT.md；不影响运行的报告细节暂缓 |
| E01 | 独立 Humble / Nav2 容器 | 完成并运行 | csci5551-room-memory；configs/environment_inventory.json |
| E02 | 两图、传感器、TF、导航、复位与停止 | 完成基础验收 | A v6 5/5、B v5 5/5；实际取消和迟到命令测试通过 |
| E03 | 原子记忆、三策略、检索、bbox 接地与任务 action | 完成原型 | 10 项纯测试；真实模型闭环通过 |
| E04 | 白名单模型正式部署与 pilot | 部分完成 | Flash-Next smoke 通过；35B/27B 尚未部署验证；所有 profile formal_ready=false |
| E05 | 正式矩阵和预算 | 算法/计划已生成，未执行 | results/planned_matrix.json 为 120 行计划；没有正式结果 |
| E06 | 规则对照、云端参考、干扰物/移动目标、最终报告 | 延后 | 不作依赖这些未执行工作的结论 |

## 验证入口

完整索引见 [docs/VALIDATION.md](docs/VALIDATION.md)。

- `results/qualification/v6_layout_a.json`：5/5；`v5_layout_b.json`：5/5。
- `results/evaluation/smoke_a_task_only_plant_v4/report.json`：无记忆搜索和当前图像接地成功，12 次模型调用。
- `results/evaluation/smoke_a_complete_plant_v2/report.json` 与 `smoke_a_selective_plant_v2/report.json`：完整/选择性记忆真实闭环成功，均为 2 次调用。
- `results/evaluation/smoke_b_selective_plant_v2/report.json`、`smoke_b_selective_tv_v1/report.json`：第二地图植物与电视 pilot 成功。
- `results/safety/stop_and_late_command.json`：机器人实际运动后取消，迟到速度命令未使它恢复运动。
- `results/development_summary.csv`：保留全部开发尝试，包括失败和取消，不计算正式研究成功率。
- `make test`：10 项测试通过；三个 ROS 包构建和 Python 3.10 编译检查通过。

不同开发版本的 smoke 不合并成正式配对成本比较。早期路径累计、转向摩擦、单束激光异常、bbox 格式、图形资源、长方形接近点和切图命令 flush 问题已记录并修复；原始失败证据未删除。

## 环境管理事实

- 机器人容器 Ubuntu 22.04 / ROS 2 Humble；宿主 Ubuntu 24.04 / aarch64 / GB10。
- ROS 域 55，Webots 控制器端口 1235，现有模型 API 127.0.0.1:18300。
- 模型暂停后的原容器遇到陈旧 NVIDIA CDI 路径，已保留文件系统和原配置，通过显式 nvidia runtime 恢复。API 与实际推理均验证成功；旧容器保留为 qwen38-flash-cdi-backup-20261106。
- 恢复细节和资源限制见 docs/OPERATIONS.md；完整私有备份在 .runtime/，不进入 Git。
- 切图使用 `python3 scripts/project.py switch --layout ...`，避免重复创建 OpenGL 上下文。停止本项目用 `make stop`，不会停止原模型或原 MemoryNavi 容器。

## 已有授权与下一阶段

用户已明确授权执行，并要求不影响闭环和实验的报告细节不阻塞实现。模型仍只允许 Qwen3.6-35B-A3B、Qwen3.8-27B、Qwen3.8-Flash-Next。实验窗口可暂停并恢复现有 Flash-Next，无须重复询问这项授权；不得改动其他无关服务。

下一阶段是核实并部署 35B/27B 的真实 checkpoint、精度及资源配置，完成独立 24 次 pilot，冻结共同预算/版本，再执行主矩阵。当前共享 Flash-Next 的缓存、并发和上下文配置没有按正式实验冻结。云端服务与费用仍未确定，不启动收费调用。

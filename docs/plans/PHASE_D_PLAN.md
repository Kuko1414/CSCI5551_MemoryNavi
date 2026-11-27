# Phase D｜单模型配对导航实验与课程交付

## Material Passport

实验计划 v1 · 2026-11-27 · experiment-agent / plan。状态为待执行。建议将已合入 `main` 的 `8c34d1f` 作为本批运行版本，开一个新的 12＋60 批次。计划发布时，新批次 pilot 为 0/12，对照为 0/60。本方负责 Spark、仿真、独立评分和数据分析；队友负责核查 agent 输入与工具决策，并承担匿名图像初审。[原始 proposal，第 I–III 节](../../CSCI_5551_RoomMemory_Proposal.pdf) · [三策略研究设计](PHASE2_RESEARCH_PLAN.md)

**要回答的问题**　在相同在线预算下，选择性房间记忆相对完整记忆能完成多少跨房间任务？当两者都找到目标时，选择性记忆节省了多少模型输入、决策时间和导航动作？无记忆组给出缺少先验语义时的探索成本。交付标准是完整配对数据、独立评分和可复算的结果，三种策略均可低于 proposal 的 80% 观测目标。

## 起点与版本归属

| 证据 | Phase D 如何使用 |
|---|---|
| 旧版 `dad5252` 已完成 12/12 pilot，9 项自动失败，3 项待人工盲评，预算 360 秒，对照 0/60 | Spark 原目录为 `results/phase2_pilot_20261121/formal_v1/`。成员可并行评完其中的 3 张匿名图。若以后续跑该批，沿用旧提交、原目录和原预算。 |
| 队友在另一工作区用 `8faa081`、团队网关启动过 pilot，分支记录了 P01 选择性组待盲评 | 队友在交接时注明该批的实际进度、版本与证据目录；已记录的槽位归属该版本。[分支进度记录](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/c2b02776cc509835c0af5c6d207febffde214f1f/PROGRESS.md) |
| C01–C03 复测中，全量组在 T01 首次接近超时后走到 0.742 m 并主动停车，自动条件通过；另两组耗尽预算。选择性失败位姿重试走到 0.629 m，朝向偏约 113°，转向后目标身份仍不确定 | 这些是开发证据。末段朝向、近景辨认和长请求进入失败分析。`8c34d1f` 已含超时计量修复 `63b591c`。本计划沿用现有工具，直接准备新批次。[复测与超时诊断](../PHASE3_AGENT_RETEST_2026-11-26.md) |

## D01　锁定工作区、数据和运行条件

**本方**从 `8c34d1f` 创建独立的运行工作树，安装锁定环境和完整快照，在 ROS 容器中挂载同一工作树到 `/project`。本次规划时的 main 工作树仅有 240 帧的索引；可复用 Spark 上已验证的同版归档，或按安装说明取得私有发布包。加载快照 `0ccffe17f2f1a08721e3`，核对 8 区域、194 对象、240 组 RGB-D，并能打开评分参考图。使用研究版 `complete_apartment`、已知地图和定位、原生 Nav2、评价专用 bridge，预留本地 Spark 单请求时段。[快照安装与重载](../SPATIAL_MEMORY_V2.md#文件与加载) · [评价栈入口](../PHASE2_B345_HANDOFF.md)

**队友**用已有的三种 T01 归档指出一次实际入模的记忆范围、当前 RGB 和下一次工具调用。无记忆组只获取公共几何与当前观察；全量组读取全部房间语义；选择性组读取获准房间、按需扩展。三组共用 skill、工具、近期历史和执行器。核查导航决策的配对 seed，以及终态身份复核的单独请求；后者按现实现关闭 thinking，计入本轮请求数和在线预算。参考答案、评分图和遥测只供独立评价。[策略契约](../MEMORY_POLICIES.md) · [终态接口](../START_TASK.md)

**完成标志**　本方和队友能从同一份记录指出代码 SHA、快照、world、模型 profile、任务矩阵和运行目录。运行使用 Spark 本机 Qwen3.6-35B-A3B NVFP4，沿用 profile 的解码参数和既有输出设置。首个 pilot 启动时由脚本将协议和矩阵写入新目录 `results/phase_d_8c34d1f/v1/`。任何改变 agent 决策、控制器或评分口径的修订另开版本；已有模拟失败照常计分。[冻结配置](../../configs/phase2_spark_formal_v1.json) · [任务](../../evaluation/phase2/tasks.json) · [矩阵](../../evaluation/phase2/matrix.json)

## D02　跑 12 次 pilot，冻结该版本的共同预算

本方串行执行 P01–P04 × 三策略，每项完整复位、创建新会话并独立确认停车。上限为每项 40 次请求、720 秒在线、1,200 秒总墙钟。把全部 12 项的实测在线秒数纳入线性 P90，乘 1.25、向上取整至 30 秒，再限制到 120–360 秒。新预算由此次 pilot 实测决定。

本方导出匿名包，队友仅凭任务、候选参考和确认帧，在 `labels.csv` 记录可见正确、错误或不确定。疑难项由另一人复核，仍无法辨认则记 `unverifiable`。同一模型的身份复核是在线成本，独立人工判读决定研究可见性。**进入 D03 的条件**是 `pilot.csv` 有 12 条已结束且有计量的真实运行，独立停车和判读齐全，`budget.json` 含 `comparison_ready=true`。旧批次的待评图不妨碍 D02 开始。[预算实现](../../evaluation/budget.py) · [匿名判读与回填](../../evaluation/phase2_review.py)

## D03　跑 60 次配对对照

本方按已存顺序执行 T01–T10 × 两次重复 × 三策略，共 20 个配对区组。一个区组三次共用指令、起点、快照和采样 seed，每个 run 用独立 cache salt。三组均采用 D02 的预算，每项最多 40 次请求、1,200 秒墙钟。队友按 run ID 协助解释目标选取、重复探索和主动结束原因；整个批次使用同一版本。

**每项验收**　计入成功须有预算内的原生主动完成、最后运动后模型见过的确认帧、正确实例的水平边界距离 ≤0.75 m、确认至停车间线速度 ≤0.025 m/s 且角速度绝对值 ≤0.08 rad/s、整轮零接触，以及独立盲评确认。被动清理停车、主动未完成、碰撞、API 失败或耗尽预算均保留。外层进程中断时先核对原 worker、episode、原子终态和实际停车，以同一次物理运行恢复归档；能确认的失败占原槽位。[独立评分器](../../evaluation/scoring_v2.py)

**完成标志**　`comparison.csv` 含 60 个唯一槽位、每策略 20 个独立判定，失败和请求用量缺失均可追溯。短期资源不足时，报告已完成数、失败数和剩余槽位，恢复同一批次后再生成完整比较。

### 执行入口

以下命令供执行阶段使用。在冻结工作树根目录完成 D01，以下示例容器名为 `csci5551-phase-d`，若名称不同请将 `ROBOT` 改为 D01 已就绪的容器。从持久终端分段运行；两次 `grade` 均在人完成相应匿名包判读后执行。[批跑操作说明](../../evaluation/PHASE2_BATCH.md)

```bash
BATCH=results/phase_d_8c34d1f/v1
ROBOT=csci5551-phase-d
.venv/bin/python -m evaluation.phase2_batch run --phase pilot --container "$ROBOT" --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch review --phase pilot --output "$BATCH"
```

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase pilot --output "$BATCH" --labels "$BATCH/review-pilot/labels.csv"
.venv/bin/python -m evaluation.phase2_batch run --phase comparison --container "$ROBOT" --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch review --phase comparison --output "$BATCH"
```

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase comparison --output "$BATCH" --labels "$BATCH/review-comparison/labels.csv"
.venv/bin/python -m evaluation.phase2_analysis "$BATCH/comparison.csv"
```

## D04　回答研究问题，报告失败和成本

| 报告问题 | 分母、指标和交付 |
|---|---|
| 相同预算下哪种策略完成得更多？ | 本方列每策略成功数／20、是否达到 16/20、终止原因和超预算数。主差值为选择性减全量，按 10 个任务整簇重采样，每簇保留两个重复，给出 95% 区间。另列开发用过的 T01–T02 与其余 T03–T10。 |
| 完成同一目标时节省了什么？ | 在同一任务、同一重复且两策略均成功的配对上，列在线秒数、调用数、输入／输出 tokens、实走路径和动作差值，并注明有效配对数。没有共同成功时标为不可估计。全体 60 项另报完成和失败的时间、导航尝试、恢复次数及整机内存峰值；token 统计标明完整 usage 的分母。性能差异和条件成本分别解释。 |
| 差异发生在哪一步？ | 队友从真实请求中摘选典型的记忆命中、无语义探索或末端取景案例；本方对齐同帧 RGB、位姿、独立距离、接触和停车结果。长请求未返回只记录已知用量。一次性快照采集当前有 171.19 秒入版采集区间，完整构建及人工成本仍未知，和在线成本分列。 |

**完成标志**　由同一 `comparison.csv` 可重建 `comparison_analysis/{summary.md,paired.csv,analysis.json}`，核心图表注明批次、分母、单位及缺失样本数。单模型、单公寓支持报告三种输入策略的实测权衡。比较容差尚未正式固定，按差值和区间描述；“最小合格模型”留待多模型实验。[分析程序](../../evaluation/phase2_analysis.py) · [离线成本依据](../OFFLINE_MEMORY_COST.md)

## D05　课程交付与后续扩展

两人合交 10–20 页、最大 12 pt 的最终报告和展示。**本方**提供可复算汇总、成功率和成本图、实际轨迹、快照重载证据及运行索引；**队友**提供三策略的实际输入示例、动作序列和一例成功／一例典型失败（按实际样本选取）。报告注明原 proposal 的双布局双模型设计及本轮收敛范围，原始请求、图像和遥测保存在 Spark，Git 提交可分享的摘要与复现入口。

主矩阵归档后，可用同一快照做连续两个目标的演示，或用一个干扰物／移位目标检查重新观察，单列演示证据。第二布局、Qwen3.8-27B 与 30 次云端补充比较按可用资源另排；云端调用需另行确定服务与费用。D05 交付时列明实际完成项与仍待验证的 proposal 承诺。

# 第三阶段 C01–C03 独立复测

2026-11-26，在 Spark 本机从交接分支 `work/phase2-agent-next` 快进到 `62e1d24c5f5983755aa54a737c16492a3ffd14a7` 后复测。全量记忆跑通一次跨房间接近、二次决策、图像确认和主动停车；另外两种策略耗尽预算。电视正反视角均给出了与实拍画面相符的终态。该版本可继续联调。每个导航条件仅一次，成功率和策略优劣仍需重复实验。[C01–C03 验收条件](plans/PHASE3_AGENT_PLAN.md)

文中 `results/` 路径相对于 Spark 上执行本轮测试的工作区 `.runtime/phase2-agent-handoff-20261123/`。

## 同一起点找冰箱

模型收到的原文为「去厨房找到冰箱。请靠近至目标水平边界0.75米内，用当前相机确认后停车并报告完成情况。」

三次使用本地 Qwen3.6-35B-A3B NVFP4、同一研究公寓、快照 `0ccffe17f2f1a08721e3`、原生 Nav2 和 `evaluation.run_native run --backend agent.runner`。每次独立复位到 w0018，导航采样 seed 为 1693368178，各回合独立 cache salt。上限为 40 个请求、360 秒在线、1,200 秒总墙钟。终态视觉复核也计入该回合。下表的终距来自独立仿真遥测。三次均确认停车，接触数均为零。运行配置（`results/phase3_retest_20261126/protocol.json`） · 逐项数据及工具序列（`results/phase3_retest_20261126/summary.json`）

| 策略 | 首轮授权房间／对象 | 模型请求／已返回 | 在线／总墙钟（秒） | 实走／终距（米） | 结果 |
|---|---:|---:|---:|---:|---|
| 选择性记忆 | 2／75 | 2／1 | 360.01／462.61 | 13.02／1.222 | 接近超时；下一次模型请求在预算截止前未返回 |
| 全量记忆 | 8／194 | 5／5 | 66.23／209.06 | 16.48／0.742 | 主动完成，距离、接触、停车和帧时序通过，图像待人工盲评 |
| 无记忆 | 0／0 | 26／25 | 360.02／800.70 | 33.30／3.558 | 探索中耗尽预算，未提交确认图 |

- **C01 目标与工具。** 两个记忆组的首个模型调用都是带授权冰箱 ID 的 `approach_target`。无记忆组查询冰箱得到空结果，尝试扩展房间被拒，之后可使用公共航点和实时相机。它多次重复语义查询并折返，本次没有走到按图像框接近目标的一步。
- **C02 失败后的动作。** 两个记忆组选择了同一接近位姿，第一次都返回 `ros_operation_timeout`，工具将停稳位姿和新图送回模型。全量组随后执行 `recover_navigation`；侧向恢复报告未完成，但位姿和视角已改变。它再次按 ID 接近，进入观察距离，主动停车。选择性组第二个请求等待约 350 秒后随预算结束。该请求期间连续 21 个服务采样覆盖约 200 秒，均为 1 个请求运行、0 个排队，服务累计生成数增加 24,752 tokens。该计数属于服务级采样，原请求缺响应和逐请求用量。服务采样（`results/phase3_retest_20261126/model_metrics.jsonl`）
- **C03 完成证据。** 全量组的 5 个请求包含 4 次导航决策和 1 次目标身份复核。模型引用最后一次运动后的第 4865 帧，独立确认帧距离为 0.7418 米。我对照 e0099 看到相同的红色门面与相邻柜体，画面仅覆盖冰箱局部。保留评分器的 `pending_visibility_review`。最终实拍图（`results/phase3_retest_20261126/complete/agent_run/agent/task-ca29299e0d634aad80698928dc98a3ea/images/b9292e7dc021fa3514505c8ea08f85e3269ff26edea6d9fc39b4286c9c3feb64.jpg`） · 独立评分（`results/phase3_retest_20261126/complete/report.json`）

无记忆回合的外层启动进程中途以 143 退出，原因未确认。原 worker 和遥测采集继续运行。按同一时钟、预算、session 和 episode 4 接回监测，独立停车后归档。外层结果缺少计时字段，表中计时取自相同终态的原子记录，26 个请求与事件逐项计数一致。接管记录（`results/phase3_retest_20261126/task_only/operator_recovery.json`） · 原始终态计量（`results/phase3_retest_20261126/task_only/agent_run/agent/terminal.json`）

## 静止状态下判断电视是否可见

两次均用无记忆策略。机器人固定在客厅同一 XY，第一次采用参考图 e0000 的朝向，第二次反转 180°。两次都只给相同的「保持原地、查看正前方 RGB、可见则完成、不可确认则报告未完成」指令。分别按当前实拍画面与主动终态是否吻合判读。每次均只发 1 个模型请求，零接触，独立停车。

| 视角 | 实拍内容 | Agent 主动终态 |
|---|---|---|
| 面向客厅（`results/phase3_retest_20261126/tv_front/agent_run/agent/task-6c751b9ae6d3409a80399f11068b8ee4/images/30aef013daa147c7a0fab8c3bc43d6ef8793690169b2a13aebcb44cf24b7fa09.jpg`） | 左侧墙上有电视，旁边为门洞 | `completed`，引用当前帧，在线 9.39 秒 |
| 反向（`results/phase3_retest_20261126/tv_away/agent_run/agent/task-f16970987db74db9a308f90516003c14/images/23e99a79a92903ae9b3465ee8af7dd84702e7abd99ce8e9b3cbbce26a14771d1.jpg`） | 正前方为玻璃窗和室外区域，未见电视 | `incomplete`，明确说明当前视角无法确认，在线 6.99 秒 |

这两次验证静止观察和终态选择。跨房间寻找电视、导航到近处后的取景仍待实测。原始指令及起点（`results/phase3_retest_20261126/stationary_tasks.json`）

## 工程判断

3 个 ROS 包构建成功。宿主测试 91 项通过、7 项因缺 ROS 或 OpenCV 跳过，其中队友新增的导航行为与流式回放 22 项全部通过。跳过项所在模块在 ROS 容器补跑，14 项通过（与宿主有重叠）。初次容器 pytest 遇到环境中无关插件版本冲突，关闭插件自动加载后完成。宿主结果（`results/phase3_retest_20261126/host_pytest.log`） · 容器结果（`results/phase3_retest_20261126/ros_pytest_retry.log`）

优先复放首次 Nav2 接近超时后的同一位姿与模型输入，分别检验末段到位和下一步决策耗时，再用不同 seed 重复 T01。无记忆组优先检查抵达公共航点后如何选择尚未观察的区域。本批五次均为开发复测，正式 12 次 pilot 和 60 项对照的版本及统计单列。

## 11 月 27 日超时后的决策与批跑判定

**可以规划下一阶段。** 首次 Nav2 超时后，选择性与全量两组的实际 HTTP 请求均携带错误原因、实测位姿、目标位姿和停稳后的新 RGB。两张入模 JPEG 的 SHA-256 与各自记录的采集帧一致。选择性组当时还剩 349.6 秒在线时间，原请求到截止未返回；同批下一回合已独立复位、正常调用模型并完成自动条件。选择性组原请求核查（`results/phase3_timeout_decision_20261127/selective_original.json`） · 全量组原请求核查（`results/phase3_timeout_decision_20261127/complete_original.json`）

在相同 Spark 模型上重放同一请求。归档的图像、记忆、工具反馈、采样配置和 cache salt 沿用原值；下表两次变更仅涉及 seed。模型响应时间含本次服务的缓存状态，不用于策略速度比较。每次等待上限 349.6 秒，均收到原生工具调用。四次模型重放（`results/phase3_timeout_decision_20261127/replays.json`）

| 恢复现场 | 耗时 | 模型的下一步 |
|---|---:|---|
| 选择性，原 seed | 13.3 秒 | 用 `navigate_to` 指向冰箱中心，实测工具返回 `object_center` 和正确 ID，机器人保持原位 |
| 选择性，仅换 seed，两次 | 6.5、8.5 秒 | 均重新调用 `approach_target`，给出已授权冰箱 ID 和 0.75 米要求 |
| 全量，原 seed | 38.6 秒 | 按 ID 重新接近；原仿真同一请求于 12.0 秒返回 `recover_navigation`，之后达到 0.742 米 |

**对单项任务的影响。** 在新仿真 episode 恢复选择性组原停车位姿，复用原记忆授权，实际执行一次两个 seed 共同选出的接近动作。独立遥测显示冰箱水平边界距离从 1.222 米降到 0.629 米，零接触。Nav2 在约 102.5 秒后再次返回超时，朝向与候选目标位姿相差约 113°，相机只看到柜体。随后操作者按工具公开的目标朝向选择两次向右 60° 的观察。当前版本的 Qwen 身份复核从 `mismatch` 变为 `uncertain`，近景只有大块红色门面，仍缺可辨认特征。该试验复现停车位姿并实际运动，原运行的规划器内部状态未重建。两次转向由操作者选取，未产生自主完成样本。动作和独立遥测（`results/phase3_timeout_decision_20261127/motion/result.json`） · 转向前后视觉复核（`results/phase3_timeout_decision_20261127/view_probe.json`） · 转向后实拍图（`results/phase3_timeout_decision_20261127/frames/img_c5cb167acd46444c8e4dcdcf51d6f7ff_e2_o1714/rgb.jpg`）

**对批量实验的影响。** 直接用本分支的 `state_of` 读取 11 月 26 日的真实报告，选择性组的预算耗尽被正确分类为 `finished`。无记忆组的外层报告缺 `execution_started` 和计时，导致分类为 `not_started`，批跑会暂停。同一回合的原子终态完整。在临时副本上用既有修复 `63b591c` 的计量恢复函数补回字段，分类恢复为 `finished`，仍保留失败、26 次请求及 360.02 秒在线耗时。无人值守前需纳入该修复或安排同回合归档恢复。该修复尚未并入本次测试的 `62e1d24`。使用新 agent 做正式研究须单列冻结版本和相配的 pilot。批跑分类核查（`results/phase3_timeout_decision_20261127/batch_check.json`）

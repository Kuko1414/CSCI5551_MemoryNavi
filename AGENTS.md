# CSCI5551 项目工作指南

进入工作区或上下文压缩后，依次阅读：

1. [PROJECT_INTENT.md](PROJECT_INTENT.md)：研究思想、用户硬约束、模型白名单。
2. [PROGRESS.md](PROGRESS.md)：真实完成状态、证据和下一步。
3. [docs/IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md) 和 [docs/RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)：当前实施取舍与运行契约；ENGINEERING_PLAN.md 保留送审参考版本。
4. [structure.md](structure.md)：当前文件和计划中的模块边界。

## 不可丢失的研究边界

- 项目研究已知房间语义记忆的选择与使用，交付包括实际跨房间导航和实验比较。
- 主输入为 JSON 历史记忆＋当前 RGB；使用已知几何地图、真值定位、统一 Nav2 执行器。
- 实验 VLM 只允许 `Qwen/Qwen3.6-35B-A3B`、`Qwen/Qwen3.8-27B`、`Qwen/Qwen3.8-Flash-Next`。机器可读名单见 [configs/model_allowlist.json](configs/model_allowlist.json)。不要恢复已作废的 4B/9B 方案，也不要把 Qwen3.6-27B 当作 Qwen3.8-27B。
- 检索器、模型上下文和在线导航不得读取评分答案或任务专用最优路线；三种策略的差异须可审计。
- 模型负责语义决策，代码负责几何接地、可达性、规划、运动和停止。
- 跨模型比较描述部署配置，区分 MoE 总参数、激活参数、量化和实测资源，不声称只隔离了模型规模。

## 工作方式

- 用户后续明确指示优先于项目文档；发现冲突时更新核心说明和进度，保留变更依据。不要将工程草案中的默认值写成用户已经确认的结论。
- 先完成最小导航闭环，再增加记忆策略和实验功能；不复制 MemoryNavi 的完整历史框架。
- 复用代码和地图时记录来源 commit、文件哈希、修改与许可证。原 MemoryNavi 工作树只作为参考，不在本项目任务中修改。
- 保存原始 proposal；审查输出单独成文，不能在审查中替作者自动改写被审材料。
- 不编造结果；mock、历史日志、单元测试和真实仿真分别记录。正式实验失败、重试和预算耗尽必须保留。
- 不把密钥、模型权重、构建缓存和大量原始运行工件提交到源码仓库。
- 用户现已明确授权执行计划，并要求不影响闭环和实验的报告细节不阻塞实现。当前以 [IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md) 和真实进度为准；不要重新要求评审卡或一般实施许可。
- 未来实验允许暂时暂停 `qwen38-flash` 并在结束时恢复；不要据此停止其他服务。云端收费调用尚未确定。

## 当前 ARS 审查状态

采用 `academic-paper-reviewer` 的 `full` 工作流，审查对象是工程计划，不是有实验结果的投稿论文。
Phase 0 配置见 [审查准备](docs/reviews/2026-11-06-engineering/PHASE0_REVIEW_SETUP.md)。用户回复“可以开始审核”后，本轮五席位审查、仲裁与综合已完成，结论为 Major Revision（可修复）。[正式审查报告](docs/reviews/2026-11-06-engineering/synthesis/EDITORIAL_DECISION.md) 与机器路线图是后续修订的依据；原工程计划保持不变。Phase 0 文件保留当时的等待状态作为历史材料，当前状态以 PROGRESS 和 review_state.json 为准。

不要重问已经确认的评审卡。用户已授权优先落实影响闭环与实验的修订，书目、缩略语及审查格式暂缓；不擅自改变模型白名单或研究目标。大修结论约束正式实验冻结，不要求在基础容器和 Nav2 编码之前取得实验结果。

## 记录与验证

代码完成后运行与改动相关的测试；纯文档变更检查链接、约束一致性和状态真实性即可。
每次交付更新 PROGRESS，列明改动、验证、证据和待办。核心思想保持稳定，详细日志留在结果目录。

## 已运行原型

构建：`python3 scripts/bootstrap.py`；启动：`make up LAYOUT=layout_a`；切图：`python3 scripts/project.py switch --layout layout_b`；测试：`make test`。命令在 README 中有完整说明。

当前使用共享 Flash-Next 做开发 smoke，不把它当作正式双模型比较。两图 10 个几何目标、三策略接口及真实模型导航已验证，详见 VALIDATION。所有正式 profile 仍未冻结。

大模型常驻时重新创建 OpenGL 上下文可能失败，优先复用既有 Webots 进程切图。模型服务的 NVIDIA runtime 恢复与备份见 OPERATIONS，不重复停服处理已经修复的历史问题。不要把 .runtime 的私有配置备份或 results 的大规模原始工件加入源码提交。

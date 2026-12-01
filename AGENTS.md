# CSCI5551 项目工作指南

进入工作区或上下文压缩后，依次阅读：

1. [PROJECT_INTENT.md](PROJECT_INTENT.md)：研究思想、用户硬约束、模型白名单。
2. [PROGRESS.md](PROGRESS.md)：真实完成状态、证据和下一步。
3. [docs/IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md) 和 [docs/RUNTIME_CONTRACT.md](docs/RUNTIME_CONTRACT.md)：当前实施取舍与运行契约；ENGINEERING_PLAN.md 保留送审参考版本。
4. [structure.md](structure.md)：当前文件和计划中的模块边界。

当前学生交付维护 Spark 单公寓、三策略导航、盲评与报告重算。优先采用 [README](README.md) 的课程版入口。历史实验 `8c34d1f` 与本版回归单列。下列带日期的决定及外部团队环境说明保留开发背景，已移出的原型和验收脚本可从精简前提交 `06a606a` 追溯。

第一阶段协作开发另读 [共同接口契约](docs/plans/INTERFACE_CONTRACT.md)、[组员 MCP／AI 计划](docs/plans/MCP_AI_PLAN.md)、[本方 ROS／仿真计划](docs/plans/ROS2_SIM_PLAN.md)。组员负责 agent/MCP，ROS 消息与执行器由本方负责；旧 /agent/* 计划已由用户替换为压缩 topic、相对 controller 与 APF；代码和验收状态以 PROGRESS 为准。

第二阶段另读 [研究计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI计划](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估计划](docs/plans/PHASE2_DATA_EVAL_PLAN.md)。2026-11-15本方B1/B2数据与图像、B3–B5底层已在work/phase2-memory实现，详见[数据契约](docs/SPATIAL_MEMORY_V2.md)、[接口交接](docs/PHASE2_B345_HANDOFF.md)、[验证](docs/PHASE2_B345_VALIDATION.md)。实际完整位姿执行仍失败，队友研究策略尚未接入，72次研究运行仍为0；不能把计划或底层测试当正式实验。

## 不可丢失的研究边界

- 项目研究已知房间语义记忆的选择与使用，交付包括实际跨房间导航和实验比较。
- 主输入为 JSON 历史记忆＋当前 RGB；使用已知几何地图、真值定位、统一 Nav2 执行器。
- 实验 VLM 只允许 `Qwen/Qwen3.6-35B-A3B`、`Qwen/Qwen3.8-27B`、`Qwen/Qwen3.8-Flash-Next`。机器可读名单见 [configs/model_allowlist.json](configs/model_allowlist.json)。不要恢复已作废的 4B/9B 方案，也不要把 Qwen3.6-27B 当作 Qwen3.8-27B。
- 检索器、模型上下文和在线导航不得读取评分答案或任务专用最优路线；三种策略的差异须可审计。
- 模型负责语义决策，代码负责几何接地、可达性、规划、运动和停止。
- 跨模型比较描述部署配置，区分 MoE 总参数、激活参数、量化和实测资源，不声称只隔离了模型规模。

## 工作方式

- 2026-11-21 用户选定有限共用修复后推进正式 12＋60，采用一人盲评加疑难复核。锁定任务、模型配置、代码版本与每个配对区组的 seed。缓存盐按运行隔离。此前“人工盲审为默认”按历史日期阅读。

- 2026-11-20 B3 已接入默认 AI 工具。六次 Spark 开发复测中冰箱 2/3、电视 0/3，正式 12＋60 待执行。较早的未接入说明按其日期阅读。见[六次结果](docs/PHASE2_SPARK_RETEST_2026-11-20.md)。

- 2026-11-19已拉取队友c7d608c并在Spark本机运行T01三策略诊断，0/3达成，正式12＋60仍为0。本机已最小修复模型别名和单system消息兼容，B3接近位姿尚未进入当前AI工具链，全局Nav2到点／重规划及大JSON成本仍有实测问题。详见PROGRESS和docs/PHASE2_SPARK_DIAGNOSTIC_2026-11-19.md；用户要求先讨论这些结果，再做最终中期报告。下文11月15日的“队友尚未接入”属于历史状态。

- 本轮队友交付位于work/phase2-memory，通过草稿PR供集成，不自动合并main。真实RGB-D包在私有仓库预发布phase2-handoff-20261115，安装命令见docs/SPATIAL_MEMORY_V2.md；Git只带当前快照JSON和合成fixture。新checkout补装与宿主记忆查询已通过，实际运动局限不阻塞队友开始A1–A6。

- 2026-11-15用户明确不需要过度校验和安全性代码，忽略不影响项目进度的bug。优先数据可用、图像／投影、实际导航、记忆策略和实验；不扩展通用防御或穷尽边界验证，不以全目录视觉审核／全部门口实走作为交接门槛。保留现有运动停止及实验必要的数据对应关系；只做与改动直接相关的必要验证。

- 2026-11-15用户要求实施B1/B2并继续B3–B5，无法独立闭合的AI部分先提供底层，让队友补skill／tool。当前快照0ccffe17f2f1a08721e3为8区域／194对象／240组RGB-D，37对象已视觉确证，拓扑均未实走认证；大图像在校验包，不进入Git。开发RoomMemoryTools全量读取不代表研究策略权限。B3共用几何和B5 evaluator已实现，不能绕过agent capability检查启用正式三策略；实现和证据以最新PROGRESS为准。

- 2026-11-14用户明确要求把已测队友代码合入main并推送。当前main以34cedf3的agent／native sim_bridge、ros_client、Nav2和研究公寓为活动入口；保留原APF／压缩传感器源码、测试和官方原样附件，但不把它们说成当前native launch已启用。Spark LAN网关、32图配置和systemd沿用main设置。后续功能分支从整合后的main派生，第二阶段仍未实施。
- 根目录 README.md 统一使用英文；用户于2026-11-09明确要求。其他中文工作记录不因本条自动翻译。
- 用户后续明确指示优先于项目文档；发现冲突时更新核心说明和进度，保留变更依据。不要将工程草案中的默认值写成用户已经确认的结论。
- 先完成最小导航闭环，再增加记忆策略和实验功能；不复制 MemoryNavi 的完整历史框架。
- 保存原始 proposal；审查输出单独成文，不能在审查中替作者自动改写被审材料。
- 不编造结果；mock、历史日志、单元测试和真实仿真分别记录。正式实验失败、重试和预算耗尽必须保留。
- 不把密钥、模型权重、构建缓存和大量原始运行工件提交到源码仓库。
- 用户现已明确授权执行计划，并要求不影响闭环和实验的报告细节不阻塞实现。当前以 [IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md) 和真实进度为准；不要重新要求评审卡或一般实施许可。
- 第一阶段约定使用 robotmcp/ros-mcp-server、Qwen 原生 tool_calls、组员运行完整 agent，本方建设ROS底层；共同topic见docs/plans/INTERFACE_CONTRACT.md。2026-11-13用户已明确第二阶段先沿用已测Docker直连ROS／原生Nav2链路，MCP迁移后置，不得将尚未接入的MCP标为完成。
- 2026-11-13用户明确可沿proposal推进研究，不再以单项全通过或80%成功率作为下一阶段开工门槛；并确认单模型三策略、沿用34cedf3已测基线、12次pilot＋60次对照。本方负责公寓记忆数据与独立评估，队友负责策略／查询权限／上下文及agent；正式双模型两布局扩展后续再做。人工盲审可见性是未收到选择时的规划默认，不是用户明确确认。
- 用户现已授权选择并启动 Spark 优化的 Qwen3.6-35B-A3B，要求 256K 上下文、单 agent、适量 KV，优先速度与能力。服务配置见 configs/qwen36_spark.json；这是新的 35B 启动授权，不恢复 Flash。
- 用户已明确网络路径为组员经 GL.iNet 的 Tailscale 子网路由访问 Spark LAN 地址。独立网关 csci5551-qwen-api 监听 192.168.8.140:8012，使用两份 Bearer key；本机后端为 127.0.0.1:8011。API 启动不依赖 Spark 的 Tailscale 客户端。客户端/CPU 实验使用工作区 .venv，ROS 和 GPU 使用各自容器。详细入口见 docs/TEAM_API.md；不要把 .env、tokens.json 或 credentials/ 内容加入 Git 或打印到日志。
- Qwen 使用用户级 systemd 单元 csci5551-qwen36.service，已 enable，用户 Linger=yes；通过 systemctl --user 或 make model-start/model-stop/model-status 管理。原 Docker 自动重启已交由 systemd 管理。2026-11-07 驱动恢复后，内核 7.0.0-1025-nvidia 已加载匹配的 NVIDIA 580.178.04 模块，服务 active/running，实际图文与 LAN API 复测通过。
- 2026-11-08 用户明确授权压缩传感器、相对运动 controller、停止和 APF 底层，替代此前与其冲突的禁止安全代码限制。仅实现已确认功能，不增加无关防御框架。start_task、prompt／skill／tools 与 AI 工具编排由队友负责。

## 当前 ARS 审查状态

采用 `academic-paper-reviewer` 的 `full` 工作流，审查对象是工程计划，不是有实验结果的投稿论文。
Phase 0 配置见 [审查准备](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/06a606accf1ca4cb3e392e6f4bf2075276532257/docs/reviews/2026-11-06-engineering/PHASE0_REVIEW_SETUP.md)。用户回复“可以开始审核”后，本轮五席位审查、仲裁与综合已完成，结论为 Major Revision（可修复）。[正式审查报告](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/06a606accf1ca4cb3e392e6f4bf2075276532257/docs/reviews/2026-11-06-engineering/synthesis/EDITORIAL_DECISION.md) 与机器路线图是后续修订的依据；原工程计划保持不变。Phase 0 文件保留当时的等待状态作为历史材料，当前状态以 PROGRESS 和 review_state.json 为准。

不要重问已经确认的评审卡。用户已授权优先落实影响闭环与实验的修订，书目、缩略语及审查格式暂缓；不擅自改变模型白名单或研究目标。大修结论约束正式实验冻结，不要求在基础容器和 Nav2 编码之前取得实验结果。

## 记录与验证

代码完成后运行与改动相关的测试；纯文档变更检查链接、约束一致性和状态真实性即可。
每次交付更新 PROGRESS，列明改动、验证、证据和待办。核心思想保持稳定，详细日志留在结果目录。

## 已运行原型

当前默认入口为已测的complete_apartment研究版本，门打开、屋顶移除，版本见assets/sources.json。2026-11-08保留的官方原文件在assets/worlds/upstream，原main附件另存complete_apartment_official.wbt；简化布局仅作历史回归。当前main整合状态和已知限制以PROGRESS为准。

构建：`python3 scripts/bootstrap.py`；默认启动官方公寓：`make robot-up`；切图：`python3 scripts/project.py switch --layout complete_apartment --robot-only`；测试：`make test`。命令在 README 中有完整说明。

此前使用共享 Flash-Next 做开发 smoke，不把它当作正式双模型比较；目前服务按用户指示已停用。两图 10 个几何目标、三策略接口及真实模型导航已验证，详见 VALIDATION。所有正式 profile 仍未冻结，最新可用权重见 MODEL_INVENTORY。

目标模型为独立容器 csci5551-qwen36，默认 profile qwen36_35b，127.0.0.1:8011/v1，256K/单请求/4 GiB FP8 KV；由 csci5551-qwen36.service 开机启动，说明见 docs/QWEN36_SPARK_DEPLOYMENT.md。此前近 256K 请求通过；驱动修复并重启后，本机四项模型验收及两份成员凭据的 LAN API 已复测通过，完整导航 pilot 仍未执行。课程 ROS 运行状态以最新 PROGRESS 为准，不能把保存图像的模型测试当作实时仿真。宿主旧 vllm028 虚拟环境存在 PyTorch 混用，不用于 GPU 服务。

大模型常驻时重新创建 OpenGL 上下文可能失败，优先复用既有 Webots 进程切图。模型服务的 NVIDIA runtime 恢复与备份见 OPERATIONS，不重复停服处理已经修复的历史问题。不要把 .runtime 的私有配置备份或 results 的大规模原始工件加入源码提交。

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

- 2026-11-11 用户进一步明确封装须由Python代码自动注入提示词、skill和tools，终端启动脚本即执行任务，不打开聊天窗口或等待输入。当前主入口main.py执行代码定义的TASK，位置参数可覆盖；agent.run_task()/arun_task()供程序直接调用。所选skill正文首次请求前注入；每次构造一个原生Agent，session_id可延续历史。交互agent.cli和service/manage仅为可选入口，不自动启动。
- 2026-11-11 用户明确实际运行在 Linux，Windows 仅作开发。Agno 工具不得无条件使用 Windows 专用常量；Linux Docker 默认 csci5551-room-memory / room-memory-entrypoint，Windows 开发默认 csci5551-native-ros-1 / sim-entrypoint.sh，操作员可分别覆盖容器和入口。下文 Windows 运行实测是开发历史，不代表部署环境要求。
- 用户后续明确指示优先于项目文档；发现冲突时更新核心说明和进度，保留变更依据。不要将工程草案中的默认值写成用户已经确认的结论。
- 先完成最小导航闭环，再增加记忆策略和实验功能；不复制 MemoryNavi 的完整历史框架。
- 保存原始 proposal；审查输出单独成文，不能在审查中替作者自动改写被审材料。
- 不编造结果；mock、历史日志、单元测试和真实仿真分别记录。正式实验失败、重试和预算耗尽必须保留。
- 不把密钥、模型权重、构建缓存和大量原始运行工件提交到源码仓库。
- 用户现已明确授权执行计划，并要求不影响闭环和实验的报告细节不阻塞实现。当前以 [IMPLEMENTATION_SCOPE.md](docs/IMPLEMENTATION_SCOPE.md) 和真实进度为准；不要重新要求评审卡或一般实施许可。
- 用户现已授权选择并启动 Spark 优化的 Qwen3.6-35B-A3B，要求 256K 上下文、单 agent、适量 KV，优先速度与能力。服务配置见 configs/qwen36_spark.json；这是新的 35B 启动授权，不恢复 Flash。
- 用户已要求两人协作 API。独立网关 csci5551-qwen-api 仅监听 Tailscale 100.100.1.71:8012，使用两份 Bearer key；本机后端仍为 127.0.0.1:8011。客户端/CPU 实验使用工作区 .venv，ROS 和 GPU 继续各自使用容器。详细入口见 docs/TEAM_API.md；不要把 .env、tokens.json 或 credentials/ 内容加入 Git 或打印到日志。
- 禁止写入任何防御性，校验性，安全性代码。一些代码都已能跑通为基础，在项目未进入多轮实验验证之前不需要过渡修改妨碍进度的bug，不论是长程任务还是单次任务，只要能跑通且代码最小化即可进行报告

## 当前 ARS 审查状态

采用 `academic-paper-reviewer` 的 `full` 工作流，审查对象是工程计划，不是有实验结果的投稿论文。
Phase 0 配置见 [审查准备](docs/reviews/2026-11-06-engineering/PHASE0_REVIEW_SETUP.md)。用户回复“可以开始审核”后，本轮五席位审查、仲裁与综合已完成，结论为 Major Revision（可修复）。[正式审查报告](docs/reviews/2026-11-06-engineering/synthesis/EDITORIAL_DECISION.md) 与机器路线图是后续修订的依据；原工程计划保持不变。Phase 0 文件保留当时的等待状态作为历史材料，当前状态以 PROGRESS 和 review_state.json 为准。

不要重问已经确认的评审卡。用户已授权优先落实影响闭环与实验的修订，书目、缩略语及审查格式暂缓；不擅自改变模型白名单或研究目标。大修结论约束正式实验冻结，不要求在基础容器和 Nav2 编码之前取得实验结果。

## 记录与验证

代码完成后运行与改动相关的测试；纯文档变更检查链接、约束一致性和状态真实性即可。
每次交付更新 PROGRESS，列明改动、验证、证据和待办。核心思想保持稳定，详细日志留在结果目录。

## 已运行原型

2026-11-11用户随后要求先全部重启再重跑七项。已重启完整Linux容器内Webots/bridge/Nav2，每项新Agent进程/会话，任务间不复位。结果：冰箱0.571962m、room_1床0.741778m和原地只读通过；电视把室外烤架/背景误认为目标，room_2未找到床，沙发原生Nav2受阻反复无位移后人工取消，doorway在同一受阻位置三次Spin均中止。没有实际接触，最终停车约(-2.043715,-7.690131,2.401007)，所有任务/工具已结束，仿真保持运行。不得沿用下文开阔位置的回正成功，把这轮误写为全部通过；详见PROGRESS及results/agent-seven-restart-20261111。

2026-11-11 最新修复覆盖下文旧状态：Agno动作结果等待按仿真时间，正式task_server默认墙钟不变；get_observation保存同帧RGB-D，pose_projection(observation_id,bbox)返回所选表面测距、裁图和approach_target，移动后重测，不能把surface_point作为导航落点或当作真值评分。最终stop(finish=True,report=...)由原生Function.post_hook结束run，普通stop不结束。Linux完整容器与原生开发共用Agent Nav2配置，现有容器仅重载Nav2保留位姿，新镜像已构建。当前ROS侧工具共10个（含body_geometry、observation_geometry），仍不得复制宿主room_memory.py。149项测试通过，真实冰箱表面0.446910m、原地只读及doorway回正0.023368rad通过；其余四项未重跑，慢渲染和偶发全局规划失败仍存在。模型与正式三策略未改，不恢复旧碰撞监督；真实状态与证据以PROGRESS最新条目为准。

2026-11-08 用户最新要求仅开放记忆查询，并通过一个 Agno Toolkit 暴露内部函数。Agent 注册 `RoomMemoryTools()`，只暴露 query_room_memory；add_room_memory/update_room_memory 方法及注册项已注释保留。按操作员 ROOM_MEMORY_LAYOUT 读取 `agent/.runtime/room_memory/<layout>.json`，否则只读 CURRENT 快照，没有则返回空；查询不创建/修改文件。不得用公寓世界真值清单填充未知探索记忆。新发现只留会话，正式实验的固定快照及三策略保持原契约。45 项 Agent 测试通过，服务未自动重启，真实模型记忆探索未验收。

2026-11-08 用户要求用 skill 教现有单 Agent 探索，已新增 `agent/skills/indoor-exploration/SKILL.md`，由 `definition.py` 的 Agno 原生 Skills/LocalSkills 加载。任务匹配时通过 `get_skill_instructions` 读取正文，组合现有五个机器人工具；不预设房间坐标，不等于新增地图/深度接地能力，也不把本地加载测试当成真实探索成功。最新部署与验证状态见 PROGRESS。

同日用户要求倒车集成到现有移动工具，不增加专用倒车工具。`navigate_to(x,y,linear,angular,reverse=False)` 默认正常导航；reverse=True 使用 Nav2 BackUp 保持朝向向正后方短距后退，速度保持正数，stop 同时取消导航/倒车。不要恢复已撤回的独立 backup 工具草稿。该开发入口不改变正式 task_server 三策略动作；实测与仿真复位须分别记录，见 PROGRESS。

同日最新要求运动由代码计算。探索使用 `navigate_to(direction=...,distance=...)`，back 自动计算正后方目标；check_occupation 返回基于实际位姿、车体轮廓和两级 costmap 的 navigation_options。不要恢复让模型计算三角坐标或凭雷达距离断定车体可通的 skill。已知 x/y 兼容入口经过原生规划及轮廓计算；侧向观察也检查转向空间并返回实际转向结果。当前已有轮廓重叠时不宣称可以自主脱困；真实状态见 PROGRESS。

用户随后明确授权“1、2、3”：Agno 局部导航临时使用 0.03 m / 0.05 rad 到达容差，动态计算误差/制动余量与限速，并在余量不足时先停、计算一次至实际通过历史点的短直线后退。motion_execution.py 中的这项执行功能是用户新授权，不适用此前不增加自动回退的旧取舍；仍不增加通用重试或恢复循环，不把回退记作原目标到达。历史仅存容器临时运行文件，不写语义记忆，正式 task_server 配置不改。本轮不复位当前重叠起点，不自动重启用户 Agent。

用户随后要求距离触发的零速/反向速度反馈：Agno 运动按 0.30 m 减速、max(0.15 m,动态预算)停车，导航停止后计算一次 0.15–0.6 m 直线后退。无适用历史时允许从实时 costmap 计算后方段，停稳复核净空≥0.22 m及转向空间；无可通段保持零速。前进/Spin/BackUp 均监测，倒车使用后方扫掠距离，不因前方近障碍同时封锁退出。本条覆盖历史点唯一来源的旧限制；不新增工具，不改变正式三策略，不自行复位或重启 Agent。

最新指示暂停上述工具层监督：用户反馈0.1478 m净空被0.15 m统一门槛锁住，要求暂不设置工具碰撞约束。当前navigate_to/get_observation直接调用Nav2 NavigateToPose/BackUp/Spin，不读额外costmap、不做轮廓预检/距离限速停车/自动回退；check_occupation只报雷达和坐标候选（feasible=null，非禁止移动）。Nav2原生避障、真实轮廓及Webots物理碰撞保留，正式三策略配置不改；旧motion_execution及阈值代码仅保留为暂停原型，不要自行重新接入。坐标仍由local_target计算，最多0.6 m，后退最多0.05 m/s。skill已同步，用户自行重启加载缓存。

用户随后强调地图已知和出门左右观察，2026-11-09进一步要求查询同时接入几何与语义，并确认当前先用已有几何。query_room_memory按同场景稳定ID合并公共geometry.json与已有语义JSON，房间始终保留几何目标，connection可包含已有几何portals；不导入世界物体/评分答案。当前公寓8个区域有边界/navigation_target，语义、portals和waypoints均空；空连接不等于不通。新增/修改仍注释，用户自行重启Agent加载说明。doorway观察以同一初始yaw左右±60°拍照并请求回正，返回两帧真实转角及heading_restored；相机固定在车体，不能宣称中止的Spin已经看过侧面。它不自动在长路径中设置门口停点。测试、真实运动及当前位置以PROGRESS最新记录为准。

2026-11-09修复ROS工具导入冲突：宿主agent/tools/room_memory.py误复制到ROS脚本目录，会遮蔽已安装的room_memory包并报缺少agno，随后多个工具解析空stdout失败。.dockerignore现排除此宿主专用文件；不得再docker cp该文件到ROS工具目录，也不要通过安装Agno掩盖同名冲突。部署核对只比较8个ROS脚本，另验证room_memory.ros_client来自/opt/room_memory/install且不依赖Agno。旧六文件全相同的证据是历史状态，不应复用为当前部署规则。本次无需重启Agent，最新真实验证见PROGRESS。

同日实际探索出现并发工具故障，设置 `parallel_tool_calls=false` 后仍复发；当前 OpenRouter Qwen3.6-35B-A3B 供应商未落实该参数，真实 API 可返回四个调用。用户要求只用 Agno 配置、不要写提示词、必须保留原生 OpenAILike。现保留 `request_params={"parallel_tool_calls": False}` 并加原生 `stop=["</tool_call>"]`，在当前 Qwen 工具结束标记处交回首个工具结果再继续；系统 instructions 仅保留身份说明。不得恢复已撤回的自定义模型类，不增加工具队列或重试。stop 依赖供应商解析，具体验证与服务状态以 PROGRESS 为准，不能声称任意模型的硬互斥；旧中断任务不自动续跑。

2026-11-08 最新 Windows 状态：为修复卡顿，使用 `scripts/native-stack.ps1` / `compose.native.yaml`，原生 NVIDIA Webots＋Docker ROS/Nav2，控制器通过 Docker exec/zlib 无损字节流转发，不需要防火墙修改。bridge 使用官方位姿/接触点跟踪缓存，五个 Agent 工具默认 `csci5551-native-ros-1`。公寓主画面开启 RTF 实测 0.886–0.971×，传感器/停车与 57 项现有测试通过。完整 Linux 容器是历史兼容入口，当前不要同时启动旧 WSL/完整 Linux 仿真。交接时机器人在 `(-8,-4)` 停止，用户自行启动 Agent。详见 docs/NATIVE_DOCKER.md；本轮没有优化后的模型导航 pilot。

构建：`python3 scripts/bootstrap.py`；启动：`make up LAYOUT=layout_a`；切图：`python3 scripts/project.py switch --layout layout_b`；测试：`make test`。命令在 README 中有完整说明。

此前使用共享 Flash-Next 做开发 smoke，不把它当作正式双模型比较；目前服务按用户指示已停用。两图 10 个几何目标、三策略接口及真实模型导航已验证，详见 VALIDATION。所有正式 profile 仍未冻结，最新可用权重见 MODEL_INVENTORY。

2026-11-08 当前 Windows 新增 `compose.simulation.yaml` / `docker/Simulation.Dockerfile`，在同一公开基础镜像容器运行 Webots R2025a、ROS 2 Humble、bridge 和 Nav2，含官方离线资产；操作见 docs/DOCKER_WINDOWS.md。默认完整公寓且主画面关闭。GPU 已确认 RTX 3090 硬件加速、真实连通性与 Layout A 短导航通过，但公寓 RTF 开启主画面 0.0395×、关闭 0.122×，未解决流畅性。Windows Agno 工具仍指向旧 WSL；不要将新容器状态当作工具已迁移，也不改动远端模型服务。

当前活动模型为独立容器 csci5551-qwen36，默认 profile qwen36_35b，127.0.0.1:8011/v1，256K/单请求/4 GiB FP8 KV；启动管理见 scripts/model_service.py 和 docs/QWEN36_SPARK_DEPLOYMENT.md。35B 图文 API 与近 256K 请求通过，尚未执行它的完整导航 pilot。宿主旧 vllm028 虚拟环境存在 PyTorch 混用，不再用于 GPU 服务。

大模型常驻时重新创建 OpenGL 上下文可能失败，优先复用既有 Webots 进程切图。模型服务的 NVIDIA runtime 恢复与备份见 OPERATIONS，不重复停服处理已经修复的历史问题。不要把 .runtime 的私有配置备份或 results 的大规模原始工件加入源码提交。

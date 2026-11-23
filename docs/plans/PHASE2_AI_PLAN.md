# 第二阶段 Plan A：队友负责三策略与Agent

> 本页保留第二阶段 A1–A6 的原始计划及当时状态。当前交接请从[第三阶段 Agent 计划（C01–C03）](PHASE3_AGENT_PLAN.md)开始。

日期：2026-11-14。状态：待实施。共享规则以[阶段研究计划](PHASE2_RESEARCH_PLAN.md)为准；本方交付见[数据／评估计划](PHASE2_DATA_EVAL_PLAN.md)。不重做MCP或机器人执行框架。

2026-11-15对接更新：本方已提供[真实快照与合成fixture／图像入口](../SPATIAL_MEMORY_V2.md)、[几何与研究runner精确接口](../PHASE2_B345_HANDOFF.md)，请据此实施A1–A6并包装几何工具／恢复skill。当前agent.runner预检不通过，不能仅声明capabilities冒充实现；完整位姿实际执行仍有失败，见[验证记录](../PHASE2_B345_VALIDATION.md)。

| 顺序 | 任务 | 完成交付与验收 |
|---|---|---|
| A1 | 从34cedf3的原生factory／runner接入研究配置 | run_task/arun_task接受固定policy、snapshot_id、run_id、limits；保留旧开发调用；一次任务固定一个快照和策略 |
| A2 | 实现三种真实上下文 | task_only无先验语义；complete每次实际提供全量JSON；selective按当前房间＋top_k=1候选＋连接组装；同一快照、同一skill和执行器 |
| A3 | 受限记忆查询与扩展 | query_room_memory新增expand；查询不能绕过当前视图。中文／英文别名、房间限制、属性和平局规则与共同计划一致；记录候选排序、授权记录和实际入模ID |
| A4 | 统一图像与文字历史 | 最近4轮文字；最新观察组＋同组投影图最多4张；旧图移出请求但保存日志。循环40次观察／投影的检查不会累积到32图上限 |
| A5 | 终态与计时 | finish-stop提供outcome和确认帧ID；记录停止帧、SDK RunError、预算和取消。finally停车单列为cleanup，不能伪造主动成功 |
| A6 | 原生请求配置与对接 | 按共同profile固定采样参数、逐轮cache_salt；按2026-11-18用户指示不显式设置输出token上限；返回原始usage与分段耗时；与本方运行器完成三策略联调 |

**实现复用。** 将main已有MemoryStore的快照加载／检索逻辑按需要抽成宿主可导入的纯Python模块，保留一份策略实现；不让宿主依赖ROS Python，也不把宿主Toolkit复制到ROS脚本目录遮蔽room_memory包。只读适配器统一读取本方快照，研究模式不优先使用个人agent/.runtime中的另一份记忆。

**交接输入。** 本方先提供小型fixture，再交付公寓CURRENT／manifest／rooms／topology、公共几何、记录字段和目标接近点函数。队友不读取task答案或评价真值，也不为某一策略修改速度、动作容差、工具参数默认值或目标完成标准。

**交接输出。** 可调用的run_task/arun_task；同任务三份实际序列化请求；每次查询的policy／snapshot／选中ID／扩展记录；完整模型和工具事件；统一TaskResult。run配置字段由操作者注入，模型无法通过工具切换策略。

**必要验证。**

- 使用同一小型快照验证全量、top-1、扩展、无命中、显式房间与同义词；检查complete未静默截断。
- task_only用空query、对象ID及room_id均不能读到隐藏语义；故意修改评分答案，agent输入和检索结果不变。
- 跨任务新session不继承语义或图片；同任务40次工具链仍只有当前图像组，帧ID与裁图正确关联。
- 完成、未完成、无finish返回、API错误、取消、预算耗尽均有明确终态；cleanup停车不变成成功。
- 三策略在同一执行器真实运行并留下可评分日志；验收不要求三项全部导航成功。

A1—A5可用本方小样例并行开发。图片历史、查询权限和终态日志属于本阶段直接实现内容；回正误差不作为全面重写导航器的理由。提交时注明代码版本、必要测试、真实联调证据和仍未解决的问题，不复制历史测试数量当新证据。

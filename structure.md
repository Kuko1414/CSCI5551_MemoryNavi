# 工作区结构

入口：PROJECT_INTENT.md 解释研究思想，PROGRESS.md 记录真实进度，README.md 提供运行命令。当前工程契约见 docs/RUNTIME_CONTRACT.md。

```text
CSCI5551_MemoryNavi/
├── CSCI_5551_RoomMemory_Proposal.pdf       保留的原始 proposal
├── PROJECT_INTENT.md / AGENTS.md          核心约束与 AI 必读入口
├── README.md / PROGRESS.md / Makefile     启动、验证与进度
├── docker/                              独立 Humble/Nav2 镜像与入口
├── scripts/
│   ├── bootstrap.py                     环境和 colcon 初始化
│   ├── project.py / inside.py            本项目进程、容器、切图和命令入口
│   ├── generate_worlds.py                两图、几何地图、理想语义记忆生成
│   ├── configure_nav2.py                 Humble 导航配置生成
│   └── check_stack.py / check_stop.py / qualify.py
├── ros2_ws/src/
│   ├── room_memory_interfaces/           Observation/Reset/Query/LoadWorld 服务与任务 action
│   ├── room_memory/
│   │   └── room_memory/
│   │       ├── sim_bridge.py             物理控制、传感器、TF、复位和独立真值发布
│   │       ├── geometry.py               公共几何点、激光过滤、深度接地和接近点
│   │       ├── snapshot.py / memory.py   原子快照、加载校验与三策略过滤
│   │       ├── memory_server.py          ROS 记忆服务
│   │       ├── model.py                  受限本地 VLM 调用与模型白名单
│   │       ├── task_server.py            语言任务闭环、预算、日志与终态
│   │       └── ros_client.py / cli.py    Nav2 和观察的任务侧接口
│   └── room_memory_bringup/              静态地图与 Nav2 启动
├── assets/
│   ├── worlds/                          自包含 layout_a/layout_b.wbt
│   ├── scenes/                          离线构造与 evaluator 用场景标注
│   ├── maps/                            PGM/YAML 和去语义的公共几何
│   └── sources.json                     原地图/轮轴数据来源与精确哈希
├── memory/<layout>/snapshot_v1/
│   ├── CURRENT                          原子发布的版本指针
│   └── versions/<digest>/               manifest、topology、rooms/*.json
├── evaluation/
│   ├── tasks.json / answers.json         固定任务与独立答案
│   ├── pilot_tasks.json                 不进入正式集的四个 pilot
│   ├── run_episode.py / scoring.py       独立运行、遥测和重评分逻辑
│   ├── budget.py / plan_matrix.py        预算规则与 120 行计划生成（不自动执行）
│   └── summarize.py                     保留全部开发尝试的汇总
├── configs/                             模型、白名单、Nav2、DDS 与环境版本
├── tests/                               必要的纯逻辑边界验证
├── docs/
│   ├── ENGINEERING_PLAN.md              送审版本参考
│   ├── IMPLEMENTATION_SCOPE.md          用户授权下的实现优先级
│   ├── RUNTIME_CONTRACT.md              当前接口、时序、预算和评分定义
│   ├── OPERATIONS.md / VALIDATION.md    运行管理、恢复记录与证据索引
│   └── reviews/                         保留的 ARS 原始审查材料
├── results/                             原始运行、图像、评分、失败、资源与汇总（不进 Git）
└── .runtime/                            PID、运行日志及私有恢复备份（不进 Git）
```

业务模块可以调用共享几何、记忆和 Nav2，但不能读取 evaluation/answers.json 或订阅评价真值。sim_bridge 的真值出口只供 evaluator；模型输入只由受限观察与记忆视图组成。原 MemoryNavi 工作树仅提供来源参考，没有运行时路径依赖。

构建产物 ros2_ws/build、install、log 不进 Git。图像、原始模型输出和模型权重不进入源码提交。首次迁移留下的旧 snapshot 根文件仅作历史数据；加载器优先解析 CURRENT 并固定到该版本目录。

# 当前项目结构与运行边界

更新：2026-11-18。main整合队友34cedf3已测agent与研究执行器；work/phase2-memory新增数据与评价底层、任务生命周期入口和三策略授权／实际输入，尚未合入main。研究目标见[PROJECT_INTENT](PROJECT_INTENT.md)，实际状态见[PROGRESS](PROGRESS.md)，启动见英文[README](README.md)。

## 当前主链

```text
main.py / agent.start_task() / agent.astart_task()
  → TaskResult、预算、请求／工具工件和独立清理停车
  → create_agent：身份提示、预加载skill、原生tools
  → Qwen原生tool_calls
  → ros_transport → scripts/run_ros_tool.py → ROS Python工具
  → Nav2 controller/behaviors → cmd_vel_nav → velocity_smoother
  → cmd_vel → sim_bridge → Webots
```

query_room_memory在宿主直接查询v2快照JSON和公共几何，不经过ROS任务服务；三策略共用spatial_memory.memory的授权视图，HTTP发送前注入实际JSON，空查询／ID不能扩大授权，selective显式扩展每次新增一个房间，见[策略契约](docs/MEMORY_POLICIES.md)。当前研究链路使用Docker直连，MCP尚未接入。get_observation保存规范同帧RGB-D；pose_projection按唯一image_id或当前范围的observation_id读取深度和采集变换。stop(finish=True)增加outcome与确认图引用；start_task统一终态与退出停车，独立验收仍由evaluation负责，见[入口契约](docs/START_TASK.md)。

## 目录职责

| 目录／入口 | 当前职责 |
|---|---|
| agent/definition.py、runner.py、main.py | 原生agent工厂、无聊天窗口的同步／异步任务入口 |
| agent/task_state.py | 每任务状态、TaskResult、原生请求／记忆JSON注入及审计、工具事件 |
| agent/context_window.py | 实际发送前保留四轮完整文字、最新观察组与同组投影最多四图，记录实测进度与图片引用 |
| spatial_memory/memory.py | 宿主／ROS共用检索、策略授权与逐房间扩展；旧ROS模块重导出 |
| spatial_memory/execution_timing.py、scripts/cancel_task_tools.py | ROS执行分段计时和每任务工具进程取消 |
| agent/skills/indoor-exploration | 当前导航skill，包含策略权限与显式扩展规则 |
| agent/tools | 观察、导航、停止、深度投影、雷达分析；room_memory.py为宿主专用Toolkit |
| agent/tools/recover_navigation.py | 宿主有限编排原生停车／雷达／后退／侧向Spin和Drive／新观察；子步骤进入任务日志与预算 |
| scripts/run_ros_tool.py | 先加载ROS room_memory包，再开放工具同目录辅助模块，避免同名导入冲突 |
| ros2_ws/src/room_memory | 已测native sim_bridge／ros_client及保留的历史研究模块 |
| ros2_ws/src/room_memory_bringup | 显式加载native Nav2参数的launch |
| scripts/project.py、bootstrap.py | Spark宿主Webots＋Humble容器，默认已测公寓；构建不自动重生成world／地图 |
| assets/worlds/complete_apartment.wbt、assets/maps | 已测研究world和匹配地图，门打开、屋顶移除、32ms步长 |
| assets/worlds/upstream、complete_apartment_official.wbt | 官方原始world与此前main附件，作为保留参考 |
| spatial_memory/ | 宿主／ROS共用的v2快照、Schema、不可变RGB-D帧、投影和接近位姿算法 |
| memory/ | 简化布局旧快照；公寓v2快照JSON，完整真实图像需安装校验包 |
| scripts/collect_spatial_memory.py、publish_spatial_memory.py、spatial_memory.py | 离线独占采集、审核后发布、包安装／校验重载 |
| scripts/robot_geometry.py | 统一几何JSON入口：接地点规划、完整位姿执行、观察／停止；不做语义目标选择 |
| ros2_ws/src/room_memory/room_memory/evaluation_bridge.py | 评价专用controller，替代普通bridge；场景恢复、隐藏实时实例边界与遥测 |
| evaluation/ | 保留旧实现；新增单模型任务／矩阵、能力预检、worker看门狗、分段计量、独立评分／重评分 |
| docker/run-evaluation-simulation.sh、evaluation/ros_io.py | 本机评价容器入口与local／docker ROS传输，不在容器中嵌套Docker |
| configs/、deploy/、clients/ | 公开配置、Spark systemd、LAN API及客户端 |
| tests/、clients/tests/ | 已发布回归测试与合并兼容性测试 |
| docs/plans/ | 第一阶段历史契约与第二阶段计划；实际进度见PROGRESS及B3–B5交接 |
| docs/history/teammate_34cedf3/ | 原分支历史说明；不作为当前工作指令 |
| results/、.runtime/ | 原始证据、缓存与运行状态，均不提交Git；本轮新增测试及诊断脚本也按用户要求仅保留本地 |
```

## 当前主要ROS接口

| 接口 | 当前内容 |
|---|---|
| /observe | 同帧RGB、32FC1深度、CameraInfo、pose、velocity、episode和observation_id |
| /camera/image_raw、/camera/depth、/camera/camera_info | 原始640×480图像与相机内参 |
| /camera/frame_info | 同帧image_id、采集session／episode、时间、内参及采集变换；v2字段见SPATIAL_MEMORY_V2 |
| /scan、/scan_raw、/odom、/tf、/tf_static、/clock | 雷达、定位与仿真时间 |
| /map | 随研究world保存的静态地图 |
| /set_motion_enabled | native sim_bridge的运动启停；AI stop还负责取消活动导航 |
| /navigate_to_pose、/spin、/drive_on_heading、/backup | 已测工具使用的Nav2动作 |
| /evaluation/telemetry | 评价端读取；不能输入在线agent或检索器 |
| /evaluation/state、/evaluation/scene_truth | 仅evaluation_bridge发布的复位状态／隐藏实时目标；不得暴露给agent |
```

## 保留的第一阶段基础设施

apf.py、apf_controller.py、relative_motion_controller.py、rgbd_transport.py、world_map.py、RelativeGoal消息、相关fixtures和测试仍在源码中。它们未接入当前native研究launch；第一阶段[接口契约](docs/plans/INTERFACE_CONTRACT.md)及[验证记录](docs/VALIDATION.md)保持历史含义。此前整套APF栈可从f7fc2de恢复，不把它与当前native控制链同时运行。

## 第二阶段计划

[研究总计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI计划](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估计划](docs/plans/PHASE2_DATA_EVAL_PLAN.md)规定单模型三策略、12次pilot＋60次对照。本方数据／图像和B3–B5底层已实现，矩阵已生成；任务生命周期、策略权限和实际输入已完成离线验收，[四图／四轮上下文](docs/CONTEXT_WINDOW.md)与[有限脱困](docs/NAVIGATION_RECOVERY.md)已接入。[六项真实模型开发联调](PROGRESS.md)已全部完成：导航成功0／6，均停车且0接触，36份实际请求审计通过；四项输出截断后missing_finish、两项预算耗尽。正式研究运行0次。[数据说明](docs/SPATIAL_MEMORY_V2.md)、[接口交接](docs/PHASE2_B345_HANDOFF.md)、[验证](docs/PHASE2_B345_VALIDATION.md)。用户已明确80%是研究目标，非开工门槛。

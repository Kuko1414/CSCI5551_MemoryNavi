# 当前项目结构与运行边界

更新：2026-11-14。main整合队友34cedf3已测agent与研究执行器。研究目标见[PROJECT_INTENT](PROJECT_INTENT.md)，实际状态见[PROGRESS](PROGRESS.md)，启动见英文[README](README.md)。

## 当前主链

```text
main.py / agent.run_task()
  → create_agent：身份提示、预加载skill、原生tools
  → Qwen原生tool_calls
  → ros_transport → scripts/run_ros_tool.py → ROS Python工具
  → Nav2 controller/behaviors → cmd_vel_nav → velocity_smoother
  → cmd_vel → sim_bridge → Webots
```

query_room_memory在宿主直接查询已有JSON和公共几何，不经过ROS任务服务。当前研究链路使用Docker直连，MCP尚未接入。get_observation保存同帧RGB-D；pose_projection按observation_id读取深度和采集位姿。stop(finish=True)在真实停车后通过原生Agno hook结束run。

## 目录职责

| 目录／入口 | 当前职责 |
|---|---|
| agent/definition.py、runner.py、main.py | 原生agent工厂、无聊天窗口的同步／异步任务入口 |
| agent/skills/indoor-exploration | 当前导航skill；三策略扩展待实施 |
| agent/tools | 观察、导航、停止、深度投影、雷达分析；room_memory.py为宿主专用Toolkit |
| scripts/run_ros_tool.py | 先加载ROS room_memory包，再开放工具同目录辅助模块，避免同名导入冲突 |
| ros2_ws/src/room_memory | 已测native sim_bridge／ros_client及保留的历史研究模块 |
| ros2_ws/src/room_memory_bringup | 显式加载native Nav2参数的launch |
| scripts/project.py、bootstrap.py | Spark宿主Webots＋Humble容器，默认已测公寓；构建不自动重生成world／地图 |
| assets/worlds/complete_apartment.wbt、assets/maps | 已测研究world和匹配地图，门打开、屋顶移除、32ms步长 |
| assets/worlds/upstream、complete_apartment_official.wbt | 官方原始world与此前main附件，作为保留参考 |
| memory/ | 简化布局已有快照；公寓语义快照仍待建设 |
| evaluation/ | 旧评分／预算代码及新复测任务定义；第二阶段矩阵适配待实施 |
| configs/、deploy/、clients/ | 公开配置、Spark systemd、LAN API及客户端 |
| tests/、clients/tests/ | 已发布回归测试与合并兼容性测试 |
| docs/plans/ | 第一阶段历史契约与第二阶段待实施计划 |
| docs/history/teammate_34cedf3/ | 原分支历史说明；不作为当前工作指令 |
| results/、.runtime/ | 原始证据、缓存与运行状态，均不提交Git |
```

## 当前主要ROS接口

| 接口 | 当前内容 |
|---|---|
| /observe | 同帧RGB、32FC1深度、CameraInfo、pose、velocity、episode和observation_id |
| /camera/image_raw、/camera/depth、/camera/camera_info | 原始640×480图像与相机内参 |
| /scan、/scan_raw、/odom、/tf、/tf_static、/clock | 雷达、定位与仿真时间 |
| /map | 随研究world保存的静态地图 |
| /set_motion_enabled | native sim_bridge的运动启停；AI stop还负责取消活动导航 |
| /navigate_to_pose、/spin、/drive_on_heading、/backup | 已测工具使用的Nav2动作 |
| /evaluation/telemetry | 评价端读取；不能输入在线agent或检索器 |
```

## 保留的第一阶段基础设施

apf.py、apf_controller.py、relative_motion_controller.py、rgbd_transport.py、world_map.py、RelativeGoal消息、相关fixtures和测试仍在源码中。它们未接入当前native研究launch；第一阶段[接口契约](docs/plans/INTERFACE_CONTRACT.md)及[验证记录](docs/VALIDATION.md)保持历史含义。此前整套APF栈可从f7fc2de恢复，不把它与当前native控制链同时运行。

## 第二阶段计划

[研究总计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI计划](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估计划](docs/plans/PHASE2_DATA_EVAL_PLAN.md)规定单模型三策略、12次pilot＋60次对照。当前完成的是代码集成与规划，公寓语义数据／策略权限／新研究矩阵尚未实施。用户已明确80%是研究目标，非开工门槛。

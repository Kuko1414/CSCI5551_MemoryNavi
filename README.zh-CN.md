# 房间选择性记忆导航

[English README](README.md) · [研究思想](PROJECT_INTENT.md) · [真实进度](PROGRESS.md)

main已整合队友34cedf3的原生Agno agent、深度投影、finish-stop和Nav2执行链。当前公寓采用已测研究版本（门打开、屋顶移除、32ms物理步长及配套地图），与保留的官方原样附件不同。官方源文件仍在assets/worlds/upstream，旧main附件为complete_apartment_official.wbt。

第二阶段计划为现有35B模型的三策略研究：12次pilot＋60次配对对照。公寓语义快照、策略接入和新矩阵仍待实施。见[总计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI计划](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估计划](docs/plans/PHASE2_DATA_EVAL_PLAN.md)。MCP迁移后置。

## Spark启动

宿主Python 3.12／uv运行agent；宿主Webots Flatpak和ARM64 Humble容器运行机器人。bootstrap依赖已有本地基础镜像memorynavi:humble-uv-20260812。

```bash
uv sync --locked
cp .env.example .env
python3 scripts/bootstrap.py
make robot-up
make status
make sensors
uv run --locked python main.py "去厨房找到冰箱，靠近后用当前图像确认并停车。"
```

先配置.env：Spark本机API为http://127.0.0.1:8011/v1，model为qwen3.6-35b-a3b，本机key可填local；队友通过GL.iNet子网路由使用192.168.8.140:8012和个人凭据。不要提交.env。连接说明见[TEAM_API](docs/TEAM_API.md)。

Linux默认工具容器为csci5551-room-memory，入口为/usr/local/bin/room-memory-entrypoint；其他部署用ROBOT_DOCKER_CONTAINER和ROBOT_DOCKER_ENTRYPOINT覆盖。main.py执行后退出，不自动启动机器人／模型或聊天界面；无参数时执行代码内的房间查询任务。程序接口为agent.run_task()/arun_task()，开发交互CLI可单独启动。

bootstrap保留Git中的已测地图／world／配置；镜像变化时先停车，再使用bootstrap.py --recreate。当前链路为Nav2→速度平滑→cmd_vel→sim_bridge；set_motion_enabled由bridge提供。工具通过run_ros_tool.py预加载ROS包，避免宿主同名Toolkit遮蔽ROS导入。

```bash
python3 scripts/inside.py ros2 service call /set_motion_enabled std_srvs/srv/SetBool "{data: false}"
make stop
make test-local
```

旧APF／RelativeGoal／压缩传感器代码和测试保留，但未接入当前研究launch；原完整栈可在f7fc2de恢复。不要同时启动两个最终速度发布者。compose.simulation.yaml含x86-64安装器及WSLg挂载，不是Spark ARM64启动方式。

最近复测按冻结类别为3/5明确成功，7项零接触，仍有32图上限、沙发类别歧义和停止／回正结果问题，详见[复测报告](docs/AGENT_RETEST_2026-11-12.md)。成功样本不等于所有问题已消失，也不代表第二阶段已完成。模型systemd、LAN网关和32图设置沿用main已验证配置，Flash保持停止。

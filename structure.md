# 学生交付版项目结构

研究环境为 Spark 上的 Qwen3.6-35B-A3B、宿主 Webots 公寓和 ROS 2 Humble 容器。演示、实验及评分命令见 [README](README.md)。

| 位置 | 当前用途 |
|---|---|
| `main.py`、`agent/` | 构造 Agno agent，加载室内导航 skill，按策略注入房间 JSON 与当前 RGB。默认演示策略为 selective。 |
| `agent/tools/` | 观察、按图像或授权 ID 接近、坐标或相对导航、有限恢复、投影、雷达、记忆查询、停车。 |
| `agent/ros_transport.py`、`scripts/run_ros_tool.py` | 将工具的 ROS 部分放到指定 Docker 容器中运行；回传动作结果、图像和运动计时。 |
| `ros2_ws/src/` | 公寓仿真、Nav2、三个 ROS 包及观察与复位接口。演示使用 sim_bridge，正式实验使用带独立真值遥测的 evaluation_bridge。 |
| `spatial_memory/`、`memory/complete_apartment/` | 读取 v2 空间记忆、按策略授权、同帧 RGB-D 读取与投影、候选接近位姿。完整图像包需安装到工作树。 |
| `scripts/bootstrap.py`、`scripts/project.py`、`docker/` | 构建和启动本工作树的 ROS 容器、Webots 与 Nav2。模型配置与 systemd 单元保存在 configs 和 deploy。 |
| `evaluation/` | 单模型任务矩阵、正式预算和终态、仿真遥测、图像盲评、配对分析。 |
| `tests/` | Agent、空间记忆、ROS 几何、评分和计量回归；小快照是合成测试样例。 |
| `results/` | 各工作树独立的本地运行工件。匿名标签、原始请求与逐回合遥测保留在对应批次。 |

Phase D v1 的正式归档对应提交 `8c34d1f`。本次精简验证与当时的研究结果分别记录于 [PROGRESS](PROGRESS.md)。

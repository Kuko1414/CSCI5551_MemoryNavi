# 房间选择性记忆导航

课程版在 Spark 上运行单个 Webots 公寓。宿主运行 Agno Agent 与 Webots，Humble 容器负责 ROS、传感器及 Nav2，独立模型服务运行 Qwen3.6-35B-A3B NVFP4。[英文完整安装与启动说明](README.md) · [课程 proposal](CSCI_5551_RoomMemory_Proposal.pdf) · [项目进度](PROGRESS.md)

1. 在仓库根目录运行 `make venv`、`cp -n .env.example .env`、`make model-status` 和 `make bootstrap`。模型端点为 `127.0.0.1:8011/v1`。宿主使用 Python 3.12，ROS 容器使用自己的系统 Python。
2. 按英文说明安装校验包并执行 `scripts/spatial_memory.py inspect`，确认快照 `0ccffe17f2f1a08721e3`、8 个区域、194 个对象。完整快照含 240 组 RGB-D。[数据说明](docs/SPATIAL_MEMORY_V2.md)
3. 运行 `make up` 启动普通公寓，`make sensors` 检查相机和深度。默认容器 `csci5551-course-slim`、ROS 域 69、Webots 端口 1251。
4. 用下方命令启动一个新任务。演示默认关闭 thinking、每项上限 50 次模型请求，使用选择性记忆，也可指定 `--policy task_only` 或 `--policy complete`。完成后执行 `make stop`。

```bash
.venv/bin/python main.py "去厨房找到冰箱，靠近后用当前图像确认并停车。"
```

评价时启动 `make evaluation`，按固定任务、配对 seed 和独立 run 缓存盐批跑。切换仿真模式前先 `make stop`。历史 Phase D 使用冻结提交 `8c34d1f`，课程版新实验使用独立结果目录。[批跑、盲评与重算](docs/PHASE2_FORMAL_RUNS.md)

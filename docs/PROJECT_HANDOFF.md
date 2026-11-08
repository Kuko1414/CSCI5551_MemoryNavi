# 项目源码与文档交接

2026-11-07 已建立私有源码仓库 [Kuko1414/CSCI5551_MemoryNavi](https://github.com/Kuko1414/CSCI5551_MemoryNavi)。后续协作以仓库 main 和各自功能分支为准，ZIP 是历史交接快照。组员开始开发前阅读 [MCP／AI 计划](plans/MCP_AI_PLAN.md) 与 [共同接口契约](plans/INTERFACE_CONTRACT.md)；本方任务见 [ROS／仿真计划](plans/ROS2_SIM_PLAN.md)。

两种包用途不同：

| 文件 | 用途 | 内容 |
|---|---|---|
| `qwen-client.zip` | 只连接 Spark 上的 Qwen 做 API 实验 | 客户端、依赖、配置样例、客户端说明与测试 |
| `csci5551-room-memory-project.zip` | 两人共同开发课程项目 | 当前源码、ROS 接口、Webots 地图、语义记忆、实验定义及项目文档 |

两份包由 Spark 所有者交给组员。生成位置为工作区 `.runtime/team_api/`。

用户指定的集中交接目录为 `/mnt/glinet/spark/Project/CSCI5551/`，其中放置两份 ZIP、已解压的 `CSCI5551_MemoryNavi/` 源码目录、根目录交接 README，以及单独的 `credentials/teammate.env`。组员将该凭据文件复制到自己的项目目录并命名为 `.env` 后使用。

2026-11-07 后续重启后 `/mnt/glinet` 尚未挂载，新的 LAN 地址与开机服务版本目前保存在本工作区 `.runtime/team_api/`，尚未同步到上述共享目录。挂载恢复后应更新两份 ZIP、展开源码和组员配置文件；共享目录中的上次版本仍包含旧地址。

完整项目包包含：

- `structure.md`：文件结构、ROS 节点、topic、TF、service/action 与数据流。
- `PROGRESS.md`：已完成工作、实测证据、已知问题和后续任务。进度文件的实际名称是 PROGRESS.md。
- `PROJECT_INTENT.md`、`AGENTS.md`、`README.md`：研究目标、协作约束和运行入口。
- `docs/`：实施范围、运行契约、模型部署、小组 API、交付测试和历史审查材料。
- `ros2_ws/src/`、`scripts/`、`clients/`、`configs/`、`docker/`、`deploy/systemd/`、`tests/`：实现、运行配置和模型开机服务。
- `assets/`、`memory/`、`evaluation/` 和原始 proposal PDF：地图、房间记忆与实验材料。`evaluation/answers.json` 仅供独立评分，不输入在线模型或检索器。

组员先读 PROJECT_INTENT.md → PROGRESS.md → structure.md，再按 [TEAM_API.md](TEAM_API.md) 配置自己的 `.env` 和 venv。API 凭据沿用单独提供的 `teammate.env`。

当前入口为 `http://192.168.8.140:8012/v1`，经 GL.iNet 的 Tailscale 子网路由访问。2026-11-07 驱动修复并重启后，模型开机服务正常运行，成员 API 的文字与保存图像推理已在 Spark 上通过；组员设备入站链路仍需对方确认。共享盘挂载及材料同步状态见上文，完整运行状态见 PROGRESS.md。

包中不附带 `.env`、私有运行目录、模型权重、现成 venv、Docker 镜像或原始运行结果。PROGRESS 中指向历史 results 的链接对应 Spark 上的证据文件。完整 ROS/Webots 仿真仍依赖已验证的基础镜像和环境，参见 [README.md](../README.md)；仅使用 Qwen API 不需要在组员电脑部署这些组件。

历史项目包保存生成时的工作区内容，当时包含尚未提交的源码与文档；目前源码基线已提交到 GitHub。ZIP 尚未随本轮计划重新生成，不是最新 Git 历史的替代品。

# Plan A：组员负责 MCP、AI tools 与 Qwen agent

日期：2026-11-07（America/Chicago）。状态：待实施；本文可直接作为组员开发任务书。

先读 [共同接口契约 v1](INTERFACE_CONTRACT.md)，再读 [本方 ROS 计划](ROS2_SIM_PLAN.md)。契约中的名称、类型、字段与状态是唯一对接依据。项目当前已具备 Qwen3.6 模型 API 和客户端；MCP 与新 agent 循环尚未实现。

## 1. 交付目标和负责范围

交付一个能在组员电脑 `.venv` 运行的 Agent Runner：接收语言目标和记忆策略，从 Spark 取得当前 RGB／JSON，调用 Qwen3.6 的原生 tools，再通过指定开源 MCP 服务驱动 Spark 的 ROS 执行器，读取结果并继续决策。

组员负责：

- Spark 上的 `ros-mcp-server` 安装、项目扩展入口、Streamable HTTP 服务及启停说明。
- 十个项目 MCP 工具的封装，其中六个语义工具暴露给 Qwen。
- 模型 tools schema、tool_call/result 消息循环、JPEG 输入、有限历史、调用预算和客户端日志。
- Spark 本机与组员电脑使用同一个 Runner；差异仅为配置的模型 endpoint 与运行位置。
- 独立交付 agent／MCP 依赖、配置样例、CLI、联调记录。

几何接地、米制目标生成、ROS 参数实现、Nav2 goal handle、传感器同步与停止由 B 实现；A 按契约调用，不复制这些功能。ROS memory service 负责三策略视图，模型不能切换策略。

## 2. 文件边界与开发顺序

建议分支：`feat/mcp-ai`，从共享 main 建立。以下为新增路径规划，不代表目前文件存在。

| 路径 | A 的交付内容 |
|---|---|
| `agent/` | 无 rclpy 依赖的 Runner、模型适配、MCP client、CLI |
| `mcp_server/` | 加载上游注册函数和项目工具的薄扩展 |
| `requirements-agent.txt` / `requirements-agent.lock.txt` | Runner 的独立可安装依赖；供本机兼容入口复用 |
| `requirements-mcp.txt` / `requirements-mcp.lock.txt` | MCP 服务依赖与上游固定提交 |
| `configs/agent.env.example` | MCP_URL、QWEN_BASE_URL、QWEN_MODEL 等公开模板 |
| `scripts/mcp_service.py` | 本项目 MCP start／stop／status 入口 |
| `tests/test_agent_mcp.py` | 必要的 tool_call 与 MCP 适配测试 |
| 本计划及 A 的使用说明 | 启动、任务、取消、证据位置 |

`ros2_ws/src/`、ROS Dockerfile、现有任务 action 和仿真控制脚本由 B 修改。共同契约的字段改动在双方合并前一致更新。根 README、PROGRESS 和 Makefile 的最终入口由 B 在联调提交中整合，避免同时改同一段。

### A1：建立 MCP 基础连接

固定上游提交 `476591ac058f58cae810cc775e50b51f8d3d757c`，用其注册入口扩展 FastMCP；运行在 Spark 的工作区 `.venv`，服务 `192.168.8.140:9015/mcp`，连接 B 的 `127.0.0.1:9095`。

先验证 MCP initialize、list_tools、get_topics、get_services、RGB 取图及参数工具。B 尚未提供服务时可用契约样例开发客户端；样例结果只能标 mock。A 不启动另一套 rosbridge。

### A2：实现项目工具封装

按共同契约注册 `start_task`、`get_observation`、`navigate`、`explore`、`approach`、`look`、`retrieve_more`、`stop`、`get_task_status`、`end_task`。

每个工具只做参数映射和 ROS 服务结果转换。CompressedImage 变为 MCP ImageContent，context_json 保持文本 JSON；32FC1 深度不转换成 JPEG 后用于接地。`navigate` 等返回 operation ID，Runner 轮询最终结果；上游通用 action 工具只用于单项联调。

### A3：实现原生 Qwen 工具循环

复用现有客户端 HTTP 能力和已部署的 `qwen36_35b` profile。模型已启用 auto tool choice 和 qwen3_xml parser，已有原生 tool_call 探针通过。

- 模型 tools 仅为六个业务工具，参数见共同契约；run／observation／tool_call ID 由 Runner 填入。
- 每轮取当前 RGB 与策略视图，发送一个决策请求；默认温度 0、关闭 thinking、512 token、required tools、禁用并行工具调用。
- 保存 assistant 原始 tool_calls，最终执行结果写为匹配 tool_call_id 的 tool message；下一轮当前图像放在 user 多模态消息中。
- 单操作完成后才继续请求模型；最近四轮动作／结果历史与当前原型一致。
- 通过 get_task_status 等待完成；stop、预算结束、用户取消均走 end_task，并保留失败请求记录。
- 记录模型 usage 原值和实际 endpoint，工具 schema 与 MCP 网络成本进入在线成本；不记录 key。

保持现有 JSON 决策原型可用于回归；新 MCP 链路使用此原生工具 Runner。A 不把原 MemoryNavi 的 exploration／completion／云端调度框架迁入。

### A4：交付可复用入口

Python 公共入口固定为异步 `agent.runner.run_task(...)`，参数为 `instruction`、`policy`、`run_id`、`inference_budget_seconds`、`profile`、`mcp_url`，另支持 `on_feedback` 回调和 `cancelled` 回调，返回与共同契约一致的结果 dict。模型 endpoint／key 从配置和环境读取。B 的 ROS action 包装调用此函数，不再维护另一套循环。

计划 CLI（实施后才可运行）：

```bash
.venv/bin/python -m agent.run --instruction "Go to the plant." \
  --policy selective --run-id teammate_a_001 --budget 360
.venv/bin/python -m agent.run --status --run-id teammate_a_001
.venv/bin/python -m agent.run --cancel --run-id teammate_a_001
```

CLI 提供 `--env-file`，默认使用本人工作目录 `.env`；模板仅含占位符。A 提供依赖安装和 MCP 启停命令，B 整合为 Makefile 入口。组员任务不需要安装 ROS 或访问本机模型权重。

## 3. A 独立完成标准

| ID | 必须可展示的证据 | 通过标准 |
|---|---|---|
| A-01 | 全新 venv 安装、模块启动、MCP initialize/list_tools | 使用交付依赖即可运行；无需 ROS Python |
| A-02 | 十工具清单与一次 ROS 服务请求／响应 | 名称、消息类型、字段完全匹配共同契约 |
| A-03 | 当前图像的 MCP 返回与 Qwen 请求 | JPEG 真正进入多模态 image_url；base64 未进入文本上下文 |
| A-04 | 原生 tool_calls 和 tool message 记录 | 六工具逐项可调用，结果与 tool_call_id 对齐；无本地假动作冒充 ROS |
| A-05 | 持续超过 5 秒的真实操作 | 提交后能轮询到结果；不把默认 MCP 短等待误当导航失败 |
| A-06 | 取消、模型请求失败和预算结束记录 | 有明确终态与 end_task 调用，失败消耗留在统计中 |
| A-07 | 本机 action 包装复用的 Runner API | 同一模块支持 CLI 与 B 的调用，反馈／取消回调可用 |
| A-08 | 开发运行的模型、工具和成本日志 | 有实际 endpoint、usage、观察 ID、操作 ID、成功／失败记录 |

如果 B 尚未交付真实 ROS 接口，A 可以交付“客户端与封装完成、真实联调待完成”；mock 通过不足以将 A 整体标记为基础设施完成。

## 4. 依赖交接与联合验收

A 开工需要：共同契约、既有 Qwen API 配置、个人凭据。A 实机联调还需要 B 给出 rosbridge 已启动、当前 layout／episode、五服务就绪及真实取图证据。凭据通过既有交付方式取得，不放进仓库。

A 向 B 交付：分支／提交 SHA、依赖锁定、Runner API、MCP 启停方式、十工具清单、日志目录、A-01～A-08 的状态与证据路径。结果放 `results/infrastructure/<run_id>/ai/`，远程机器保留同结构；Git 中只保留简短验收摘要。

联合运行 `layout_a_pilot_o02`、`layout_b_pilot_o02` 的三策略共六次 smoke，组员真实设备另完成取图、跨房间运动和取消。完成后 A 负责汇总模型／MCP 成本，B 负责独立评分和实际运动证据。两份计划共同满足契约的联合标准后，第一阶段才完成；正式双模型实验另行开展。

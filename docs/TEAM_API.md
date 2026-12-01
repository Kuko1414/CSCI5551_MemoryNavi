# 两人协作、GL.iNet 路由 API 与工作区 venv

用户明确网络路径为：组员 → Tailscale → GL.iNet 子网路由 → Spark LAN 地址 192.168.8.140。两位成员共享一份 Qwen3.6-35B-A3B NVFP4；模型保持 256K 上下文、max_num_seqs=1、4 GiB FP8 KV。

| 用途 | 地址 / 入口 |
|---|---|
| Spark 本机推理后端 | `http://127.0.0.1:8011/v1`，csci5551-qwen36 |
| 两人实验 API | `http://192.168.8.140:8012/v1`，csci5551-qwen-api |
| model | `qwen3.6-35b-a3b` |
| 本机 venv | 工作区 `.venv/`；VS Code 默认解释器已指向此目录 |
| 客户端 | `clients/qwen_client.py`；[组员步骤](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/06a606accf1ca4cb3e392e6f4bf2075276532257/clients/README.md) |

代理绑定 Spark 的 LAN IPv4 192.168.8.140，采用每人独立 Bearer key；GL.iNet 负责远程子网路由。启动代理无需调用 Spark 上的 Tailscale CLI 或配置 Serve。推理后端仍监听 127.0.0.1:8011。

2026-11-08 多图配置：每次请求的完整 `messages` 最多携带 32 张图片，包含历史轮次中随请求重发的图片；每张最多 1,048,576 像素。一个任务可以继续通过后续请求发送新观察。组员 agent 负责图片历史的保留与去重，达到上限时裁剪上下文；文本与图像合计仍受 256K 上下文限制。LAN 网关的请求体上限为 16 MiB，内嵌 base64 图片计入该大小。配置与验证见 [模型部署说明](QWEN36_SPARK_DEPLOYMENT.md)。

当前状态（2026-11-07）：驱动已恢复为 580.178.04，Qwen systemd 服务运行正常。从 Spark 访问 LAN 入口，两份成员凭据的模型发现与文字生成通过，组员凭据的保存图像分类/框格式及 SSE 传输通过；证据在 results/team_api/recovery_20261107/。组员电脑经 GL.iNet 的实际入站链路未在本轮验证。

## 发给组员

将 `.runtime/team_api/credentials/teammate.env` 交给组员，在对方的客户端目录保存为 `.env`。所有者自己的文件为 `owner.env`；当前工作区 `.env` 初次配置为 owner。文件权限为 0600，凭据目录为 0700，凭据不进入 Git。

可发送完整项目源码，或使用 `.runtime/team_api/qwen-client.zip` 客户端包。包内只有客户端、依赖、示例配置和使用说明；凭据单独交付。Codex 没有自动向组员发送消息或凭据。

组员参与整个课程项目开发时，使用 `.runtime/team_api/csci5551-room-memory-project.zip` 源码与文档包，其中包含 structure.md、PROGRESS.md、PROJECT_INTENT.md、AGENTS.md、README.md 和 docs/。两种包的内容见 [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md)。

发送前执行 `make package-client`，再用 `.venv/bin/python scripts/package_client.py --check` 核对包与源码一致。包内带源码哈希清单和客户端回归测试。2026-11-07 已完成一次全新 venv 的交付演练并修复异常路径问题，见 [CLIENT_HANDOFF_CHECK.md](CLIENT_HANDOFF_CHECK.md)。

组员不需要模型权重、CUDA、Docker 或 ROS 即可使用 API 客户端。完整机器人仿真仍需要已验证的 ROS/Webots 环境。

## 本工作区

```bash
make venv
make api-check
make test-local
```

`requirements.txt` 保存直接依赖，`requirements.lock.txt` 保存本次 venv 安装版本。venv 负责 HTTP 客户端、CPU 逻辑测试和数据处理；ROS 2 Humble 节点仍运行在 Ubuntu 22.04 容器的 Python 3.10 中，GPU 引擎仍在独立推理容器中。

远程机器如果也具备项目仿真环境，可先在 shell 中导入 `.env`：

```bash
set -a
source .env
set +a
make up LAYOUT=layout_a PROFILE=qwen36_35b
```

项目启动器会把 QWEN_BASE_URL 和 QWEN_API_KEY 转交给本机 ROS 容器；ModelClient 仅接受配置中明确列出的远程入口，校验真实模型身份。日志记录实际 endpoint，API key 不写入 profile 或实验结果。已经运行的任务节点需要在停止当前任务后重启，才会读取新的环境变量。

## Spark 所有者管理

```bash
make api-start
make api-status
make api-stop
.venv/bin/python scripts/team_api.py rotate --member teammate
```

API 网关和推理模型分别管理：`api-stop` 停止远程入口，`model-stop` 停止推理。网关只转发模型发现、chat/completions、completions 和带鉴权的 health；没有转发缓存重置、metrics 或其他后台接口。SSE 禁用代理缓冲，允许 900 秒读等待，便于长上下文请求。两份 key 可以分别轮换；轮换后成员更新 `.env`。

网关访问日志只记录成员标签、方法、路径、状态与耗时，不记录 key、提示词或响应正文。Spark LAN 地址变更时，需要同时更新 configs/team_api.json、configs/models.json 的允许入口和组员 `.env`。正式实验期间两人约定轮流独占；本机直连请求与远程请求共用模型队列，远程墙钟包含网络和等待，不能当作纯 GPU 推理时间。

## Flash 后台关闭状态

- `qwen38-flash` 和历史备份容器均 stopped，restart policy 已改为 no。
- 旧 `qwen-lan-api`（转发 18300）已停止并取消自动重启。
- 旧 Tailscale Serve HTTPS 入口只指向 Flash，经保存配置后清除；当前 Serve 配置为空。
- 没有发现额外 Flash systemd 单元。既有 `vllm.service` 实际指向旧 35B FP8，检查时已 inactive/disabled，未将它误当 Flash 修改。

状态与此前配置记录在 `.runtime/team_api/`。其他项目的 API 服务未停止。

## 验证范围

`results/team_api/gateway_validation.json` 记录无 key/错误 key/大小写变化拒绝、两份 key 的模型发现、同时提交的两个真实生成请求、图像 SSE，以及后台接口拒绝。`project_adapter.json` 记录项目真实 ModelClient 经鉴权网关生成合法 bbox 动作。工作区 venv 与 Humble 容器的 15 项测试均通过，venv 依赖检查通过。

上述成功测试是在地址切换前由 Spark 发往其旧 Tailscale IP 完成的历史验证。新的 GL.iNet 路由入口为 192.168.8.140:8012；待驱动恢复后，组员执行 `--models` 和一次生成，以确认远端路由及推理可用性。

交付演练新增 13 项客户端回归测试；当前 `make test-local` 共 28 项，ROS 容器保持 15 项。修复后的流式客户端遇到提前 EOF 或错误事件会失败，支持读取前取消，且会在上下文退出时关闭请求。

代理行为依据 [Nginx proxy 模块](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)；鉴权 key 使用大小写敏感的正则匹配，因为 [map 的普通字符串匹配](https://nginx.org/en/docs/http/ngx_http_map_module.html) 不区分大小写。

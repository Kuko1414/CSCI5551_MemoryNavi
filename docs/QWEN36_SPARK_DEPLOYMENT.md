# Qwen3.6 单 agent Spark 服务

配置日期：2026-11-06。用户要求：256K 上下文、单 agent、适量 KV，速度和能力优先。运行验收结果见本文末尾；正式实验配置仍未冻结。

两人协作入口为 `http://192.168.8.140:8012/v1`，组员通过 GL.iNet 的 Tailscale 子网路由访问 Spark 的 LAN 地址。本页的 8011 是 Spark 本机后端。工作区 venv、成员凭据和客户端见 [TEAM_API.md](TEAM_API.md)。模型并发及 KV 配额没有因两人协作而扩大。

2026-11-07 状态更新：内核 `7.0.0-1025-nvidia` 的 GPU 模块已补齐，驱动为 `580.178.04`。`csci5551-qwen36.service` 已 enable、active/running，用户 `Linger=yes`，本次启动 NRestarts=0。本机四项真实模型验收及两份成员凭据的 LAN API 已通过；证据见 results/model_validation/20261108T023252Z/ 和 results/team_api/recovery_20261107/。本轮未重跑近 256K 容量或正式导航实验。

| 项目 | 配置 |
|---|---|
| 基座 / checkpoint | Qwen3.6-35B-A3B / nvidia/Qwen3.6-35B-A3B-NVFP4 |
| Revision | 1355db6a052410cfd62085d94b58866fd0f2c3c5 |
| API / model | http://127.0.0.1:8011/v1 / qwen3.6-35b-a3b |
| 容器 | csci5551-qwen36；与 ROS 容器分离 |
| 引擎 | vLLM 0.28.0、PyTorch 2.13.0+cu130、FlashInfer 0.6.17 |
| 内核 | Marlin W4A16 MoE，FlashInfer attention；MTP3 draft 使用 Triton |
| 上下文 / 并发 | 262,144 token（输入＋输出），max_num_seqs=1 |
| KV | 固定 4 GiB，FP8；不按剩余内存自动扩大缓存 |
| 预填充 / CUDA 图 | 4096 token 分块；capture size=4，适配 MTP3 的单请求 decode |
| GDN 状态 | float32 SSM，align prefix cache |
| 视觉 | 每次请求最多 32 张图（含随请求发送的历史图片），每张最多 1,048,576 像素，保留当前 640×480 RGB；视频未启用 |
| 思考 | 服务默认启用；导航 ModelClient 沿用按请求关闭思考的短 JSON 协议 |

启动参数来自 [vLLM 官方 GB10 recipe](https://github.com/vllm-project/recipes/blob/main/models/Qwen/Qwen3.6-35B-A3B.yaml)，并按用户的单请求用途调整并发、缓存和预热。4 GiB 是工程选择，不是用户指定数值；引擎报告可用 KV 容量 336,228 token，约为单条 262,144 上下文的 1.28 倍。它包含混合缓存布局的开销，不代表允许额外并发。

2026-11-08 用户要求任务支持多张图片，`--limit-mm-per-prompt` 的 `image.count` 从 1 调整为 32。32 是本轮工程起始上限，不是已冻结的实验预算。按 [vLLM 参数定义](https://docs.vllm.ai/en/stable/configuration/engine_args/#--limit-mm-per-prompt)，限制作用于一次请求的完整 messages，历史轮次与本轮的图片合计计数；不限制整个任务累计拍摄或分次发送的图片数。width/height 是预热尺寸提示，实际像素预算由 `--mm-processor-kwargs` 的 max_pixels 控制。图像与文本共用 256K 上下文，单请求并发和 4 GiB KV 保持原配置。

这允许 agent 在任务内携带多次观察。具体保留哪些任务图片、如何去重与裁剪由组员的 agent 管理，三种记忆策略应使用相同规则；放宽服务容量不等于默认加载历史房间证据图片。

## systemd 开机启动

单元源文件：[csci5551-qwen36.service](../deploy/systemd/csci5551-qwen36.service)。Spark 已启用该用户单元，且 `loginctl show-user kuko1414 -p Linger` 返回 yes，用户管理器会随开机启动。单元启动现有模型容器并保持连接，异常退出后重新启动；Docker 容器自身的 restart policy 设为 no，统一由 systemd 管理。

```bash
systemctl --user start csci5551-qwen36.service
systemctl --user stop csci5551-qwen36.service
systemctl --user restart csci5551-qwen36.service
systemctl --user status csci5551-qwen36.service
journalctl --user -u csci5551-qwen36.service -f
```

已有 `make model-start/model-stop/model-status` 也转交给该单元。`enabled` 表示已配置开机启动，模型加载完成仍以 `/health` 和实际请求为准。

若以后需要按新参数重建模型容器，先停止 systemd 单元，再用 `python3 scripts/model_service.py start --direct` 执行已有 Docker 部署入口，最后启动 systemd 单元接管。

## 使用

```bash
make model-start
make model-status
python3 scripts/model_service.py logs
make model-stop
```

模型容器由 systemd 单元启动和停止；首次创建容器的部署入口仍为 scripts/model_service.py。模型权重只读挂载，Flash 保持停止。ROS/Webots 使用独立入口。API 网关仍通过其 Docker restart policy 随 Docker 启动。

镜像由 [Qwen36.Dockerfile](../docker/Qwen36.Dockerfile) 构建；[配置](../configs/qwen36_spark.json) 固定本地镜像 ID。基底是本机已有的官方 CUDA 13 / PyTorch 2.13 ARM64 镜像，标签虽含 Flash，实际安装的引擎与加载的 checkpoint 均明确为本文配置。FlashInfer 保留基底中配套的 Python/cubin/JIT 0.6.17，区别于 vLLM wheel 声明的 Python 0.6.16.post3，必须以本机实际验收为准，不能宣称原封不动复现官方镜像。

三个权重分片以及 tokenizer、配置与官方公布哈希一致，见 [校验清单](../configs/qwen36_verified_weights.json)。本机已有的权重可直接复用，无需再次下载或修改；约 21.82 GiB 文件大小不是完整运行占用。

## 已排除的问题与边界

首次尝试的宿主 vllm028 虚拟环境实际从 vllm_nightly 加载 PyTorch 2.11，而其 vLLM wheel 要求 2.13，存在组件混用。首次预热发生 OOM，第二次被内存保护提前停止；两次日志保存在 .runtime/qwen36_deployment/。最终改用隔离容器和 safetensors loader，未修改原宿主环境或其他模型权重。运行时切换及分块同时变化，因此不把 OOM 的根因完全归因于单一因素。

首个容器尝试曾单独降级 FlashInfer Python，因 cubin 版本不一致而在模型加载前失败，已改为保留完整匹配组件。此失败日志也保留。显式 nvidia runtime 沿用已验证方式，避开主机陈旧 CDI 清单。

实验默认 profile 改为 qwen36_35b，但 formal_ready=false。本次服务探针不替代 24 次 pilot、预算冻结或正式导航结果；256K 容量探针也不等于完整长上下文能力 benchmark。

## 验收

- 2026-11-08 多图参数已通过容器重建生效，systemd active/running、NRestarts=0、OOMKilled=false，启动最低主机可用内存 71.79 GiB。`results/model_validation/multi_image_20261108/summary.json` 记录双图识别、两轮带图历史、单消息及跨消息合计 32 张不同的 640×480 保存帧通过；33 张返回预期 400；从 Spark 访问本机 LAN 网关的组员凭据 32 张请求通过。首次双图探针字段名不符的原响应保留于 attempt_01/。本轮没有重跑近 256K 容量或物理导航。
- `results/model_validation/20261108T062113Z/summary.json`：多图配置生效后，现有文字选择、思考、单图分类/框格式和原生工具调用四项验收通过。
- `results/model_validation/20261107T051918Z/summary.json`：4 项真实检查通过，涵盖 JSON 对象选择、思考推理、Webots 图像分类与框格式、工具调用。
- `results/model_validation/20261107T051759Z/webots_image.json`：先前宽泛探针正确识别电视，但返回 bbox_2d 而非指定 bbox，保留为契约失败；明确 JSON 模板后通过，不计作模型完全遵循任意输出指令的证据。
- `results/model_validation/20261107T051923Z/summary.json`：261,888 token 输入实际完成，正确召回中间的唯一键值，端到端 159.10 秒。输入采用原生 non-thinking 聊天模板；该合成探针验证容量和一次召回，不代表完整长上下文准确率。
- 模型及 MTP 加载报告 21.97 GiB；启动期间主机最低可用内存 74.16 GiB。当前任务节点已改为 qwen36_35b，机器人保持停止；项目 10 项测试通过。
- `results/model_validation/serving_measurement/streaming.json`：两次预热后的独立短文本请求，各输出 512 token，端到端吞吐 86.33 / 79.37 token/s，首个内容 token 延迟 0.170 / 0.177 秒。该口径包含 prefill 和传输，不是排除 prefill 的 decode benchmark，也没有测量原版同条件基线。
- 同目录 `project_adapter.json`：直接调用项目 ModelClient，返回合法 `approach`＋bbox 动作，通过当前导航协议检查；未执行物理运动。
- 同目录 `final_state.json`：最终容器 running、零重启、OOMKilled=false；模型 GPU 进程占用 29,106 MiB（约 28.42 GiB），主机可用内存约 73.49 GiB，Flash 保持停止。此值是一次运行后快照，不是峰值。

结果目录时间使用 UTC；本轮对应 Chicago 2026-11-06 晚间。原始错误、输出和日志均保留，未执行正式导航 pilot。

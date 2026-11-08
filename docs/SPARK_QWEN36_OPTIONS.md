# Qwen3.6 MoE 的 DGX Spark 部署候选

后续已执行用户授权的 256K 单请求部署；当前配置、实际权重校验和运行结果以 [QWEN36_SPARK_DEPLOYMENT.md](QWEN36_SPARK_DEPLOYMENT.md) 为准。本页保留部署前的候选调研记录。

调研日期：2026-11-06。仅检查公开模型卡、GitHub README 与启动配置；本轮没有下载权重、执行远程脚本或启动模型。Flash 保持停止。下列速度是上游公布的文本测试结果，不是本机视觉导航实测，也不构成跨仓库性能排名。

## 当前建议

优先验证 **NVIDIA Qwen3.6-35B-A3B-NVFP4 + vLLM 官方 GB10 recipe**，然后才比较社区内核方案。它属于现有白名单基座的量化部署。优化包括权重精度、MoE/attention 内核和推测解码，不意味着重新训练了一个 Spark 专用基座。

[NVIDIA 模型卡](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4) 明确列出文本、图像和视频输入，并提供 Spark 启动配置。保留图像输入符合本项目“历史 JSON＋当前 RGB”的要求；模型卡能力声明仍须通过本机 GPU 图文生成确认。

## GitHub 方案与证据

| 来源 | 已查到的内容 | 对本项目的用途 |
|---|---|---|
| [vllm-project/recipes：35B-A3B](https://github.com/vllm-project/recipes/blob/main/models/Qwen/Qwen3.6-35B-A3B.yaml) | GB10 标为 verified；NVIDIA NVFP4 配置固定 vLLM 0.28.0，FlashInfer attention、Marlin MoE、FP8 KV；可选 MTP3，draft 使用 Triton。上游报告 8K 输入/256 输出、并发 1：decode 97.7 tok/s，平均端到端 3.95 s | 首选部署基线；不能启用其可选的 text_only / language-model-only |
| [NVIDIA/dgx-spark-playbooks：NVFP4](https://github.com/NVIDIA/dgx-spark-playbooks/blob/main/nvidia/nvfp4-quantization/README.md) | 官方 Spark 量化与部署流程，推荐低并发交互使用 Qwen MoE W4A16 配方；W4A4 experts-only 是另一条路线 | 说明选用权重布局的依据；已有可用权重时不必重新量化 |
| [agenticmarc/qwen36-nvidia-nvfp4-dgx-spark-vllm](https://github.com/agenticmarc/qwen36-nvidia-nvfp4-dgx-spark-vllm) | 同一 NVIDIA checkpoint，vLLM 0.24.0，固定镜像 digest 与模型 revision；作者报告 2048 输出 token 单流 91.89 tok/s，按 completion tokens / 整次请求墙钟计算 | 借鉴版本固定和工具调用验证；与官方 recipe 的 decode 口径不同，不能直接比快慢 |
| [kelnei/vllm-qwen36](https://github.com/kelnei/vllm-qwen36) | 包含 Spark 配置及 Unsloth 35B MoE 测试；2026-10-04 的 vLLM 0.30.0 单流 decode 90.3 tok/s，1024 输出 token、3 次均值，排除 prefill | 较新上游内核的备选；默认 compose 是 Qwen3.6-27B，必须更换模型，不能直接用于本项目 |
| [MiaAI-Lab/Unsloth-Qwen3.6-35b-NVFP4-DGX-Spark](https://github.com/MiaAI-Lab/Unsloth-Qwen3.6-35b-NVFP4-DGX-Spark) | GB10/SM121 定制镜像，B12X linear 后端与混合精度层 fallback；作者报告 500 输出 token、并发 1 的 decode 95.1 tok/s | 进一步优化候选；增加自定义镜像维护成本，未证明比官方方案更适合我们的负载 |

版本、量化格式和内核必须成套核对：官方 ModelOpt/Marlin 配置与社区 compressed-tensors/FlashInfer 配置不能只替换模型路径后混用。较新仓库的原生 FP4 路径也不能据此推断较旧 recipe 错误。

## 已检查的视觉与默认值

- [agenticmarc 启动脚本](https://github.com/agenticmarc/qwen36-nvidia-nvfp4-dgx-spark-vllm/blob/main/scripts/start.sh) 没有禁用视觉，但 README 的验证项是文本和工具调用；不能称其已验证视觉导航。
- [MiaAI 启动脚本](https://github.com/MiaAI-Lab/Unsloth-Qwen3.6-35b-NVFP4-DGX-Spark/blob/main/start.sh) 明确允许每次最多 4 张图片。仓库简介仍提到 Fast，当前脚本实际使用 `unsloth/Qwen3.6-35B-A3B-NVFP4`，不能与本机 Fast 目录自动等同。其 0.80 内存利用率、24 并发、262K 上下文和 thinking 默认值不适合直接照搬到 Webots 共存的单机器人服务。
- [kelnei Spark compose](https://github.com/kelnei/vllm-qwen36/blob/main/docker-compose.spark.yml) 当前为 v0.30.0、0.78 利用率、64 并发；README 的图像验证特别指向 Qwen3.8，不能外推为 35B MoE 视觉验收。
- [Weschera 的 SGLang 备选](https://github.com/Weschera/qwen-sglang-dgx-spark) 支持 35B MoE，但作者已撤回先前 10–40 倍优于 vLLM 的说法：两边缓存设置不同。它不是本项目当前改换后端的依据。

## 对接本地库存与下一步

本机已有 ModelOpt NVFP4（21.82 GiB 权重）及 Fast、RedHatAI、kyaky、FP8 候选，见 [MODEL_INVENTORY.md](MODEL_INVENTORY.md)。这些数字是权重文件逻辑大小，不是服务总占用。此前已通过文件结构及 CPU 图文前处理检查，未完成 35B GPU 推理。ModelOpt 目录的缓存来源包含镜像仓库，仍须核对上游 checkpoint/revision，不能仅凭目录名认定为 NVIDIA 官方同一版本。

后续部署建议使用保留视觉的单并发、有限上下文、non-thinking 配置；先在项目实际完整记忆提示上确认上下文余量。测量当前 RGB＋短 JSON 的有效输出率、对象 ID/bbox 正确性、TTFT、整次决策 P50/P95 和 Webots 共存资源，再比较 MTP 关闭与开启。控制各记忆策略的缓存设置与初始状态，保留失败和重试成本。上述为待执行验证，不是已批准或已完成的配置冻结。

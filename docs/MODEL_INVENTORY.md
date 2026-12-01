# 本地模型库存

当前服务状态更新：Qwen3.6 已设为 systemd 开机服务，但宿主当前 7.0 内核缺少 GPU 驱动模块，模型暂未加载。下列 GPU 验证结果为此前成功记录，不能作为当前服务可用性的判断。

Flash-Next 已按用户最新指示停止，保持关闭，不按旧的临时暂停记录自动恢复。权重和容器保留。机器人项目容器仍运行，但 existing_flash profile 对应的推理后端当前不可用。

后续部署更新：NVIDIA Qwen3.6-35B-A3B-NVFP4 已成为活动服务，官方全权重校验及 GPU 图文生成通过，256K 单请求容量已实测。当前 profile 为 qwen36_35b，见 [部署说明](QWEN36_SPARK_DEPLOYMENT.md)。其他变体仍只做过文件/CPU 前处理检查。

## 项目白名单内的本地资产

| 基座 / 本地变体 | 权重大小（GiB） | 当前校验 |
|---|---:|---|
| Qwen3.6-35B-A3B-FP8 | 34.89 | 分片/头部/索引通过；图文前处理通过；GPU 推理待测 |
| Qwen3.6-35B-A3B-NVFP4 | 21.82 | 官方全权重哈希一致；GPU 图文/JSON/工具调用和近 256K 请求通过；当前活动服务 |
| Qwen3.6-35B-A3B-NVFP4-Fast | 22.02 | 分片/头部/索引通过；图文前处理通过；GPU 推理待测 |
| Qwen3.6-35B-A3B-NVFP4-RedHatAI | 23.32 | 分片/头部/索引通过；图文前处理通过；GPU 推理待测 |
| Qwen3.6-35B-A3B-NVFP4-kyaky | 20.97 | 分片/头部/索引通过；图文前处理通过；GPU 推理待测 |
| Qwen3.8-Flash-Next NVFP4 + FP8 hybrid | 120.86 | 已有真实导航 smoke；本轮停止服务 |
| Qwen3.8-Flash-Next 原 NVFP4 快照 | 123.57 | 分片/头部/索引通过；本轮未启动 |
| Qwen3.8-27B | — | 在已检查目录及缓存中未发现本地权重 |

35B 变体位于 `/home/kuko1414/model/`。Flash-Next 位于 Hugging Face 缓存的 `models--nvidia--Qwen3.8-Flash-Next-NVFP4/snapshots/`。大小仅为权重文件的逻辑字节总和，不是运行显存；缓存副本可能共享文件，不能把各行简单相加当作实际磁盘占用。

## 其他资产

- Qwen3.6-27B-NVFP4：20.42 GiB，分片与视觉权重存在；它不是 Qwen3.8-27B，不在当前导航模型白名单内。
- Qwen3.6-35B-A3B-speculator.dspark：1.77 GiB，投机解码辅助权重，无独立 tokenizer/视觉编码器，不能作为独立导航 VLM。
- multilingual-e5-small：约 0.44 GiB，文本向量模型；MemoryNavi 的模型目录另有同类资产，不作为导航 VLM。

## 检查边界

初次库存检查读取实际 config、分片索引与 safetensors 头部，核对引用张量存在和数据偏移未超文件范围。五套 35B 均包含 333 个视觉张量，并通过离线 CPU 图文前处理。后续仅对 NVIDIA ModelOpt NVFP4 完成全部分片哈希及 GPU 生成验证；其余候选没有全权重校验或 GPU 生成结果。没有进行跨变体速度或导航成功率排名。

前处理运行时：Transformers 5.15.1，PyTorch 2.13.0+cu130，vLLM 0.1.dev20073+g8e685d198。RedHatAI 的前处理配置采用嵌套 processor_config.json，实际离线检查已通过，不能因缺少旧式文件名误判不可用。

现阶段可以进入部署验证的是五套 35B 候选；具体选择应依据后续实际资源和生成测试，不按 Fast 名称或发行方 README 的速度数字排序。各目录的确切配置哈希、元数据 revision 和检查记录见 [local_model_inventory.json](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/06a606accf1ca4cb3e392e6f4bf2075276532257/configs/local_model_inventory.json)。

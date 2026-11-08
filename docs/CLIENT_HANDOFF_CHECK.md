# 组员客户端交付前试运行

日期：2026-11-07（America/Chicago）。结论：发现的三个客户端异常路径问题已修复，重新生成的 ZIP 已通过隔离环境试运行，可交付组员进行其设备上的连接确认。

后续状态：API 已按用户要求改为 GL.iNet 路由可达的 `192.168.8.140:8012`；宿主重启后的 GPU 模块缺失导致当前推理暂不可用。本文保留当时的成功试运行证据，当前服务状态见 [部署说明](QWEN36_SPARK_DEPLOYMENT.md)。

## 发现与修复

| 复现的问题 | 修复后的行为 |
|---|---|
| SSE 在 `[DONE]` 之前结束，旧客户端仍正常退出 | 抛出明确的断流错误，CLI 非零退出；部分输出不能记为成功 |
| 流式请求在读取首事件之前调用 close，响应连接未关闭 | 可关闭的流对象立即关闭连接；退出 client/stream 上下文也会清理未读请求 |
| `.env` 中 QWEN_BASE_URL 只有变量名、没有值时触发 AttributeError | 在发请求前给出可操作的配置错误 |

同时增加 timeout、输出 token 数及 URL 配置检查；HTTP 错误保留服务端说明并隐藏凭据，流内错误事件也不会被当作正常生成。CLI 的错误退出没有长 traceback。

## 实际验证

- 从待发 ZIP 解压到与工作区分离的临时目录，清除 QWEN/PYTHONPATH 环境继承，创建全新 venv，按 requirements.lock.txt 安装；依赖检查通过。
- 使用组员凭据完成模型发现、JSON 生成、中文 SSE 与 usage、思考模式、真实 Webots 图像分类/框、工具调用。
- 实际发起流式请求，分别在读取前和输出中途取消；之后的生成请求仍成功。
- 不存在的模型返回可读的 HTTP 404 错误；缺失配置文件及零输出限制以退出码 2 失败，不发出误导性的成功结果。
- 工作区 28 项测试通过，其中原有 15 项也在 Humble 容器中通过；ZIP 内的 13 项客户端回归测试在隔离 venv 中独立通过。
- 新包内文件与源码及 MANIFEST.json 一致，没有凭据或 `.env`，并包含保护 `.env` 和 `.venv` 的 .gitignore。
- 模型与小组 API 持续运行；Flash、历史备份和旧 LAN 代理仍停止且 restart=no。

证据位于 `results/team_api/handoff_20261107/`：`clean_install.log`、`client_faults_before.json`、`bundle_smoke.json`、`bundle_smoke.log`、`final_state.json`。异常路径复现属于受控故障注入，不是模型服务发生过相应故障的记录。

## 交付与范围

更新后的包：`.runtime/team_api/qwen-client.zip`。本次 SHA-256 为 `71b45229416707a0d064a14d000e41d86504a196dc20d9ac00aaf785cec07861`。组员凭据文件保持原位置且未轮换。

后续修改客户端后执行 `make package-client`，发送前用 `.venv/bin/python scripts/package_client.py --check` 检查是否过期。

本次运行环境为 Spark 上的隔离 Linux ARM64 venv，经 Spark 自身的 Tailscale 地址访问网关。没有使用组员的另一台电脑，也没有执行 Windows/macOS 系统测试或正式机器人导航 pilot。对方仍需运行一次 `--models` 和生成请求，以确认其设备的入站访问权限。

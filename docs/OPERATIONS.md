# 环境管理与恢复记录

最新状态：Qwen3.6 systemd 开机服务已运行，本机后端地址为 127.0.0.1:8011，GL.iNet 路由入口为 192.168.8.140:8012。2026-11-07 已确认 7.0 内核的 NVIDIA 580.178.04 驱动正常，本机与 LAN API 真实推理复测通过。Flash 保持关闭，课程 ROS 容器当前停止。下文“模型服务恢复”是历史记录，当前操作见 [QWEN36_SPARK_DEPLOYMENT.md](QWEN36_SPARK_DEPLOYMENT.md)。

## 项目组件

| 组件 | 所在位置 | 管理入口 |
|---|---|---|
| Webots R2025a | 宿主 Flatpak，外部控制器端口 1235 | `scripts/project.py up/stop/switch` |
| ROS 2 Humble / Nav2 | `csci5551-room-memory` 专用容器，ROS 域 55 | `scripts/bootstrap.py`、`scripts/inside.py` |
| 既有 Flash-Next | `qwen38-flash`，原 127.0.0.1:18300 | 按用户指示保持停止 |
| Qwen3.6-35B-A3B NVFP4 | `csci5551-qwen36.service` 管理同名容器，127.0.0.1:8011 | `systemctl --user` 或 `make model-start/model-stop/model-status` |
| 小组远程 API | `csci5551-qwen-api`，192.168.8.140:8012 | `make api-start/api-stop/api-status`，见 [TEAM_API.md](TEAM_API.md) |
| 客户端 / CPU 实验 | 工作区 `.venv` | `make venv`、`make api-check`、`make test-local` |
| Qwen3.8-27B | 尚无本地权重 | 未部署 |

当前默认模型为专用单请求开发服务，正式 pilot 尚未完成，不能将功能探针延迟当作正式性能基准。数据、日志和失败证据保存在当前工作区，不写入原 MemoryNavi 工作树。

已解除的驱动阻塞：此前内核 7.0.0-1025-nvidia 缺少匹配 GPU 模块，导致 nvidia-smi 和模型启动失败。用户修复并重启后，modinfo 已指向当前内核的 nvidia.ko，nvidia-smi 报告 580.178.04；服务与真实图文生成均恢复。原因与修复记录见 [GPU_DRIVER_RECOVERY.md](GPU_DRIVER_RECOVERY.md)。

Flash 两个容器与旧 LAN 代理均已取消 Docker 自动重启，旧 Tailscale Serve 转发已清除。新 API 和模型分别管理；api-stop 只停止小组远程入口。两个客户端共用一份单请求模型，正式实验期间需协调独占时段。

## 显存与地图切换

既有 Flash-Next 当时报告占用 90490 MiB（约 88 GiB）GPU 内存。在它常驻时，新建 Webots OpenGL 上下文曾发生 `GL_OUT_OF_MEMORY`。更换地图优先使用：

```bash
python3 scripts/project.py switch --layout layout_b
```

该入口让既有 Webots 进程加载另一个受限 world，并重启项目 ROS 容器，清除旧 TF、动作及回合状态；不会重建整个图形进程。控制器检查实际对象坐标与所选 scene 是否一致，错误绑定不会进入运动。

此前首次图形启动使用过暂停 Flash 的方法；当前 Flash 已按用户要求保持停止，不执行旧的恢复流程。当前 35B 模型由独立入口管理；启动结果必须检查 `/v1/models` 和实际推理，不能只看 Docker running 状态。不得停止其他服务。

## 2026-11-06 模型服务恢复

本轮暂停模型后，原容器恢复失败：主机生成的 `/var/run/cdi/nvidia.yaml` 仍引用 `libnvidia-egl-wayland.so.1.1.21`，而当前安装的是 `1.1.23`。系统 CDI 刷新需要 sudo 密码，本轮未修改主机 CDI 或驱动。

已采用经过 `nvidia-smi` 验证的显式 `nvidia` runtime 恢复服务：

- 对原停止容器建立本地文件系统快照，保留其运行代码与缓存。
- 原容器保留为 `qwen38-flash-cdi-backup-20261106`。
- 现有名称 `qwen38-flash` 保持原 Cmd、Env、bind mounts 和 loopback 端口；仅改变 GPU 接入方式，避免使用陈旧的持久 CDI 清单。
- 已逐项比对配置，并通过 `/v1/models` 以及返回 `{"ready":true}` 的实际推理探针。
- 私有完整配置备份和恢复收据在 `.runtime/qwen_flash_recovery/`，不进入 Git；不在文档中复制完整环境变量。

主机 CDI 清单仍有陈旧路径。管理员后续可按 [NVIDIA 官方 CDI 文档](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/cdi-support.html) 刷新；本项目不自动索取密码、不创建伪造的旧版库文件，也不改写既有模型权重或服务启动参数。


## 2026-11-08 Webots Flatpak GLX 恢复

宿主NVIDIA驱动已是580.178.04，但Flatpak只安装了580.173.02图形扩展，Webots新建GLX上下文失败。本轮只安装用户级匹配运行库，没有改宿主驱动，也没有为此停止模型：

```bash
flatpak install --user --noninteractive -y flathub org.freedesktop.Platform.GL.nvidia-580-178-04//1.4
```

安装commit为85f323e0955a43d3a2d4cb1d3dba40cfc87c3647498be8ca25e1f28afcaee9e4，随后Webots真实图像及运动验收通过。测试期间始终复用同一Webots进程，只重启课程ROS容器。生产启动使用make robot-up；--test-obstacles仅启用验收夹具，测试完切回普通resume --robot-only。

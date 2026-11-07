# 环境管理与恢复记录

## 项目组件

| 组件 | 所在位置 | 管理入口 |
|---|---|---|
| Webots R2025a | 宿主 Flatpak，外部控制器端口 1235 | `scripts/project.py up/stop/switch` |
| ROS 2 Humble / Nav2 | `csci5551-room-memory` 专用容器，ROS 域 55 | `scripts/bootstrap.py`、`scripts/inside.py` |
| 既有 Flash-Next | `qwen38-flash`，127.0.0.1:18300 | 保持既有服务；项目只调用本地 API |
| 课程候选 35B/27B | 预留 127.0.0.1:8011 | 尚未部署/冻结 |

默认模型服务仍是共享开发服务，因此不能将其 smoke 延迟当作正式性能基准。数据、日志和失败证据保存在当前工作区，不写入原 MemoryNavi 工作树。

## 显存与地图切换

既有 Flash-Next 当时报告占用 90490 MiB（约 88 GiB）GPU 内存。在它常驻时，新建 Webots OpenGL 上下文曾发生 `GL_OUT_OF_MEMORY`。更换地图优先使用：

```bash
python3 scripts/project.py switch --layout layout_b
```

该入口让既有 Webots 进程加载另一个受限 world，并重启项目 ROS 容器，清除旧 TF、动作及回合状态；不会重建整个图形进程。控制器检查实际对象坐标与所选 scene 是否一致，错误绑定不会进入运动。

如果首次图形启动资源不足，用户已允许在实验窗口暂停并恢复 `qwen38-flash`。先启动仿真再恢复模型，且必须检查 `/v1/models` 和实际推理，不能仅据 Docker 的 running 状态声称恢复。不得停止其他服务。

## 2026-11-06 模型服务恢复

本轮暂停模型后，原容器恢复失败：主机生成的 `/var/run/cdi/nvidia.yaml` 仍引用 `libnvidia-egl-wayland.so.1.1.21`，而当前安装的是 `1.1.23`。系统 CDI 刷新需要 sudo 密码，本轮未修改主机 CDI 或驱动。

已采用经过 `nvidia-smi` 验证的显式 `nvidia` runtime 恢复服务：

- 对原停止容器建立本地文件系统快照，保留其运行代码与缓存。
- 原容器保留为 `qwen38-flash-cdi-backup-20261106`。
- 现有名称 `qwen38-flash` 保持原 Cmd、Env、bind mounts 和 loopback 端口；仅改变 GPU 接入方式，避免使用陈旧的持久 CDI 清单。
- 已逐项比对配置，并通过 `/v1/models` 以及返回 `{"ready":true}` 的实际推理探针。
- 私有完整配置备份和恢复收据在 `.runtime/qwen_flash_recovery/`，不进入 Git；不在文档中复制完整环境变量。

主机 CDI 清单仍有陈旧路径。管理员后续可按 [NVIDIA 官方 CDI 文档](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/cdi-support.html) 刷新；本项目不自动索取密码、不创建伪造的旧版库文件，也不改写既有模型权重或服务启动参数。

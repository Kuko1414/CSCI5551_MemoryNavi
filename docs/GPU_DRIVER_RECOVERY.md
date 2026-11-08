# GPU 驱动故障与恢复记录

检查日期：2026-11-07（America/Chicago）。故障已解除：用户修复并重启后，已实测当前内核加载 NVIDIA 580.178.04，Qwen 服务及实际推理正常。下文保留修复前的软件包查询、APT 模拟与操作步骤，无需在已恢复的机器上重复执行。

## 原因

故障时运行内核为 `7.0.0-1025-nvidia`，对应目录没有 `nvidia.ko`；GPU 模块只存在于 `6.17.0-1029-nvidia` 下。因此当时 `modinfo nvidia` 找不到模块，`nvidia-smi` 无法连接 GPU，Docker 无法创建模型进程，LAN 网关因后端未启动返回 502。

这些检查确定当时内核缺少匹配 GPU 模块。已安装的 nvidia-fs 模块不能替代 GPU 驱动模块。

恢复实测：`modinfo -F filename nvidia` 返回 `/lib/modules/7.0.0-1025-nvidia/kernel/nvidia-580-open/nvidia.ko`；服务 active/running、enabled、NRestarts=0，用户 Linger=yes。本机健康与模型发现 HTTP 200，既有 JSON、思考、图像和工具调用四项检查通过，两份成员凭据的 LAN 文字生成通过。证据见 `results/team_api/recovery_20261107/` 与 `results/model_validation/20261108T023252Z/`。

## 推荐步骤

在 Spark 终端执行，sudo 密码由操作者在终端输入。

```bash
systemctl --user stop csci5551-qwen36.service
sudo apt update
sudo apt install --no-install-recommends \
  linux-modules-nvidia-580-open-7.0.0-1025-nvidia \
  linux-modules-nvidia-580-open-nvidia-hwe-24.04 \
  nvidia-driver-580-open
```

本次模拟结果为 15 个包升级、2 个新装、1 个移除；驱动组件会更新到 580.178.04，旧 `linux-modules-nvidia-580-open-6.17.0-1029-nvidia` 会被移除。此后不能再把旧 6.17 的现有 GPU 模块当作回退保障。实际执行前以 APT 当时显示的变更为准；这里没有使用自动确认选项。

安装成功后更新当前内核的启动镜像：

```bash
sudo update-initramfs -u -k 7.0.0-1025-nvidia
modinfo -k 7.0.0-1025-nvidia -F signer nvidia
```

签名查询应返回非空结果。完成后保存工作，再执行 `sudo reboot`；这会中断当前连接和其他正在运行的服务。

重启后先确认 GPU：

```bash
nvidia-smi
systemctl --user status csci5551-qwen36.service
```

已启用的 systemd 用户服务会自动启动模型。等待模型加载完成后，在 Spark 上执行：

```bash
curl http://127.0.0.1:8011/v1/models
```

本机成功后再用项目的 `make api-check` 确认 `192.168.8.140:8012/v1`。若 nvidia-smi 已恢复而容器仍报告 CDI 问题，再检查 nvidia-cdi-refresh.service 的状态；不要把 GPU 驱动缺失和旧 CDI 路径混为同一故障。

依据：[NVIDIA Spark 系统修复指南的签名驱动安装流程](https://docs.nvidia.com/dgx/dgx-spark/boot-repair.html#scenario-3-install-signed-nvidia-driver-packages)，以及本机 apt-cache 与 apt-get -s 的实际结果。本文采用官方仓库的预编译模块路线。

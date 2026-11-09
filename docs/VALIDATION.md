# 当前实现验证记录

验证对象：可运行课程原型。以下记录不是两模型正式性能比较。

## 2026-11-08 官方 complete_apartment

当前默认地图已切为官方R2025a完整公寓，环境保真测试验证Viewpoint之后的官方环境节点未改写。只附加当前机器人和必要运行配置；原文件、来源哈希与运行副本均保留。

[真实报告](../results/complete_apartment/qualification_v1/report.json) **3/3通过、零接触**：压缩图像与帧信息、0.4m前进及±60°转向、原有家具附近APF／主动急停。[状态读回](../results/complete_apartment/qualification_v1/readback.json)确认实际layout为complete_apartment，Nav2地图与780个碰撞轮廓导出的栅格一致。[相机画面](../results/complete_apartment/qualification_v1/rgb.jpg)来自完整公寓。

官方地图专项测试与原回归共本地40项通过，ROS容器29项通过。地图导出首次遇到内部PROTO的getId限制，已改为递归组合变换；原日志位于results/complete_apartment/initial。官方语义记忆、评分任务和跨房间完整导航尚未验证；默认门状态保持官方配置，当前APF净空参数未为门洞放宽。

## 2026-11-08 新 ROS 底层

[最终实测报告](../results/infrastructure/20261108_live_v3/report.json) **9/9通过**；[汇总与源码指纹](../results/infrastructure/20261108_live_v3/summary.json)记录整轮零接触。场景是实际Layout A，动态障碍通过显式测试控制器插入可碰撞Webots Solid；雷达中断是暂停真实发布。

| 验收 | 结果 |
|---|---|
| 压缩RGB／depth／元数据 | 640×480、时间配对；毫米PNG最大误差约0.50mm；cmd_vel唯一发布者为apf_controller |
| 三个相对目标 | 前进、60°转向、组合目标均完成并停稳；最大位置误差0.1176m、航向误差0.0868rad |
| 前方突现障碍 | 正常导航中断，拒绝新动作，反向退离到释放净空，旧正常速度未覆盖APF |
| 前后夹障 | 只作允许的有限退避，最终blocked且无接触 |
| 侧墙／墙角 | 全周雷达参与，实际退离后释放 |
| 有出口的窄通道 | 沿可行方向退出，再保持停车 |
| 主动急停 | APF和旧速度均被压制；显式解除后才恢复退避 |
| scan中断 | 超时零速、取消正常动作；数据恢复后等待新命令 |

本地38项测试通过；宿主venv缺cv2跳过的图像测试已在Humble执行，容器共27项通过。三个ROS包构建通过。正常模式重新启动后，[RGB-D样例](../results/infrastructure/20261108_normal_start/rgbd/frame_info.json)再次取得；测试夹具未加入生产sim_bridge。

[上一轮v2](../results/infrastructure/20261108_live_v2/report.json)的失败保留：速度队列积压造成实际停车延迟，改为收发深度1后修复；有限窄通道存在出口，原测试过早期待blocked，改为验证实际退出或无解停车。此前启动错误与修正见PROGRESS。

以下两图几何导航和模型smoke为先前执行链的历史证据；本轮没有重跑正式模型导航或Layout B新APF验收。

## 物理导航

| 地图 | 通过目标数 | 原始汇总 |
|---|---:|---|
| Layout A | 5/5 | [v6_layout_a.json](../results/qualification/v6_layout_a.json) |
| Layout B | 5/5 | [v5_layout_b.json](../results/qualification/v5_layout_b.json) |

全部目标通过实际 Nav2 移动、可见实例、≤0.75 m 边界距离、静止及整轮零接触判定。两个布局使用当前相同的边界式接近点算法；完整遥测和每次目标的报告均保留。

## 真实模型闭环

| 运行 | 策略 | 调用次数 | 独立评分 |
|---|---|---:|---|
| [smoke_a_complete_plant_v2](../results/evaluation/smoke_a_complete_plant_v2/report.json) | complete | 2 | 通过 |
| [smoke_a_selective_plant_v2](../results/evaluation/smoke_a_selective_plant_v2/report.json) | selective | 2 | 通过 |
| [smoke_a_task_only_plant_v4](../results/evaluation/smoke_a_task_only_plant_v4/report.json) | task_only | 12 | 通过 |
| [smoke_b_selective_plant_v2](../results/evaluation/smoke_b_selective_plant_v2/report.json) | selective | 2 | 通过 |
| [smoke_b_selective_tv_v1](../results/evaluation/smoke_b_selective_tv_v1/report.json) | selective | 2 | 通过 |

这些运行使用本机 Flash-Next 的不同开发阶段配置。它们证明三策略与第二布局的真实接口可用，不能拼成正式成功率或成本优势结论；35B/27B 尚未完成本地 pilot。

## 其他检查

- 10 项纯测试通过：策略权限、房间消歧、原子快照、损坏/中断重载、深度投影、明确 bbox 坐标制、可达性、非正方形接近点、激光异常、评分、预算和白名单（部分测试覆盖多条边界）。
- Python 3.10 下源码编译检查通过，三个 ROS 包 colcon 构建通过。
- [真实取消与迟到指令检查](../results/safety/stop_and_late_command.json)通过；确认机器人曾运动，取消后漂移约 1.8e-8 m，无接触。
- 已通过生产入口 `project.py switch` 切图，控制器以实际对象位置校验世界身份。
- 原模型 API、实际推理、命令/环境/挂载/端口保持一致的检查已通过；恢复细节见 [OPERATIONS.md](OPERATIONS.md)。

## 保留的开发失败与限制

- 早期无记忆运行暴露了轮胎侧向摩擦、单束激光深度异常以及 bbox 坐标约定不匹配；失败/取消原始记录保留。
- Layout B 的早期启动因 OpenGL 分配失败而没有进入物理任务；相应服务准入失败未删除。
- 原接近算法对长方形短边停得过远，B 沙发首次评分失败；修正边界算法后重新通过。
- 切图初版未 flush Supervisor 命令，世界身份保护正确拒绝了不匹配场景；修复后入口通过。
- `geometric_a_fridge_01` 的早期路径累计含复位跳变，不用于路径成本分析。
- 全部尝试见 [development_summary.csv](../results/development_summary.csv)，没有删除失败后计算研究成绩。
- 当前 profile 均 `formal_ready=false`；尚无正式双模型、正式预算、120 次主试验或嵌入式设备结论。

机器索引：[validation_summary.json](../results/validation_summary.json)。结果目录被 Git 忽略，原始证据保留在当前工作区；将来迁移或分享时须另行携带。

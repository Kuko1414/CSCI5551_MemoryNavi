# 当前闭环契约

## 2026-11-15 空间记忆和研究底层

当前分支增加 [v2 数据与图像契约](SPATIAL_MEMORY_V2.md)、[B3–B5 接口](PHASE2_B345_HANDOFF.md)。native bridge 提供同帧 /camera/frame_info，工具保存唯一 image_id 对应的原尺寸 RGB-D 和采集变换；不会因此启用下文历史 APF 或独立压缩 topic。开发记忆查询能加载 v2 全量快照，尚不具研究策略权限。

共用几何入口提供 plan_approach／execute_goal_pose；评价端具备独占 scene reset、隐藏真值、进程预算监控和可重评分日志。完整 [x,y,yaw] 实际执行仍有超时；agent.runner 研究能力预检未通过。计划矩阵为 12＋60，已执行研究次数为 0；不要把底层 mock 或几何诊断当成正式策略实验。下文未更新的旧接口按其历史日期阅读。

## 2026-11-14 main整合后的当前入口

用户已要求整合队友34cedf3。当前main使用原生agent、sim_bridge／ros_client及native Nav2参数，入口为make robot-up后执行main.py；/set_motion_enabled由native bridge提供，速度链为Nav2→cmd_vel_nav→velocity_smoother→cmd_vel→bridge。代理工具通过run_ros_tool.py避免宿主同名Toolkit遮蔽ROS包。原始RGB-D和观察服务有效；下文第一阶段的压缩topic、RelativeGoal、robot/stop和APF不是此launch的活动接口。相关源码／测试仍保留，原整套栈见f7fc2de。活动研究world与官方原样附件分开保存，详见README与assets/sources.json。

## 历史契约与第二阶段计划

状态：开发实现；当前默认官方complete_apartment，参数尚未经过完整两模型pilot冻结。

2026-11-14第二阶段新增约定见[研究计划](plans/PHASE2_RESEARCH_PLAN.md)：用户已确认单模型三策略、已测34cedf3执行链及12＋60次运行规模，MCP后置。研究入口计划扩展run_task/arun_task的policy／snapshot_id／run_id／limits，查询受策略约束，finish-stop绑定确认图像；这些接口目前尚未实现。新阶段采用明确的单模型预算profile和默认人工可见性盲审，不能把下文历史ROS task_server的24项预算／64像素规则当作本阶段已经验收的能力。底层topic和main原型保留原实现，研究world／执行器版本需独立绑定。

2026-11-08用户指定官方完整公寓。原文件保留，运行版只附加机器人及必要运行配置；环境、家具和门状态不改写。已知占据地图来自实际碰撞几何。下面记忆／评分定义仍是历史简化布局的合同，官方地图的语义数据与评分任务未迁移。

2026-11-08 本方底层接口已按 [共同契约 v2](plans/INTERFACE_CONTRACT.md) 实现，包含压缩图像、相对目标、机器人状态和APF。旧 /agent/* 服务方案已替换。以下记忆／评分部分仍描述保留的原型；正式三策略结果尚未冻结。

## 共享能力与信息边界

所有策略使用同一世界、几何地图、观察服务、相机参数、几何观察点、接地算法、Nav2 和停止逻辑。

| 信息/动作 | task_only | complete | selective |
|---|---|---|---|
| 当前 RGB、机器人 pose、opaque 几何观察点 | 有 | 有 | 有 |
| 历史房间语义记录 | 无 | 全部 | 当前房间＋检索候选 |
| 拓扑语义连接 | 无先验 | 全部 | 当前房间到所有已选候选所需连接 |
| explore / look / 当前 RGB bbox approach | 有 | 有 | 有 |
| navigate(object_id) | 无先验对象 ID，拒绝越权 ID | 当前视图 ID | 当前视图 ID |
| retrieve_more | 拒绝 | 拒绝 | 还有候选时允许 |
| 实例分割、正确答案、评分反馈 | 无 | 无 | 无 |

`/query_memory` 的 policy 由任务运行配置固定；模型输出不能修改它。`task_server` 只从返回视图构造允许的 object ID 表。公共观察点由房间几何内的固定采样规则生成，过滤碰撞区域，不根据任务答案放置。语义关系和别名来自离线场景标注。

当前候选默认 top_k=1，追加检索逐批扩大；未命中则使用公共几何搜索。原工程计划 top_k=2 在三房间场景中可能退化为全量输入，因此采用可记录、可扩展的一房间起始值，并在 pilot 冻结。保留退化或无收益任务，不据正式结果筛选。

## 观察、TF 与几何

Webots `sim_bridge` 是 `map→odom`、`odom→base_link` 和传感器 TF 的唯一发布者。`map→odom` 为恒等；机器人位置及航向来自 Supervisor，平地研究使用平面航向。图像坐标为右/下/前，机器人坐标为前/左/上。

RGB 与 RangeFinder 均为 640×480、水平 FOV=1.4，安装在相同位置 `[0.12,0,0.5]`（相对 base_link）；每 160 ms 同步更新。Observation 返回同一物理采样时刻的 RGB、深度、CameraInfo 和 pose，带 episode 与 observation ID。

bbox 公共接口明确使用 0–1000 整数归一化坐标，统一转换成 0–1 后做投影，不按数值大小猜坐标制。接地取框中央区域有效深度的中值，拒绝过小、越界、过期回合或无效深度；以相机内参投影后变换到 map。深度和几何真值不输入 VLM。记忆对象和当前图像点都经过公共地图的可达接近位置生成，VLM 不输出世界坐标或速度。

原始 LiDAR 保留在 `/scan_raw`；`/scan` 使用环形三束中值，清除实测遇到的孤立近距离深度边缘异常。连续三束近障碍会保留。Nav2 和独立近距运动门使用同一个过滤结果，真实接触由 Supervisor 单独记录。

## 运行状态与停止

单个 task_server 同时只接受一个任务。动作采用 `navigate`、`explore`、`approach`、`look`、`retrieve_more`、`stop`；未知动作、无权限 ID 和无效目标均拒绝，最多一次决策修复。

两人协作 API 的推理并发仍为 1。ModelClient 默认使用本机 8011，也允许配置中明确列出的 192.168.8.140:8012 LAN 入口，组员经 GL.iNet 的 Tailscale 子网路由访问；远程请求必须提供 API key，记录实际 endpoint，但不把 key 放入 profile/事件日志。远程请求墙钟包括网络和排队，正式计时须协调独占。连接与 venv 说明见 [TEAM_API.md](TEAM_API.md)。

导航经标准 NavigateToPose，先等待生命周期 active。结束或取消会请求 /robot/stop(false)，撤销活动目标并清零正常速度；APF仍可独立退避。主动 /robot/stop(true) 或 /set_motion_enabled(false) 才锁定全部运动，需要显式 enable(true) 解除并等待新请求。最终 cmd_vel 只由 apf_controller 发布，深度为1，避免旧速度排队。sim_bridge 保留0.5秒指令超时及复位停车。原型模型推理期间没有正常导航，APF仍可能因近障退避；AI后续需以观察ID和新位姿处理这种中断。

每次 episode：停止旧任务 → teleport/resetPhysics → 增加 episode ID → 等待新传感器 → 清除两级 costmap → 开始新任务。仿真时钟不因单次 episode 复位而回跳；世界切换则重启项目栈。路径长度和碰撞计数忽略复位的前两个物理步，避免把 teleport 算作移动。

## 成功评分

模型停止使用当时输入图像的 observation ID。独立 evaluator 从该帧检查：

1. 到正确目标水平包围盒边界不超过 0.75 m。
2. 对应实例分割可见像素至少 64。
3. 线速度 ≤0.025 m/s、角速度 ≤0.08 rad/s。
4. 整个 episode 无真实接触事件，模型主动停止且未超预算。

错误实例、未主动停止、超时、取消和执行失败都不成功。缺少停止帧时，成功请求不能被判为成功；已知执行失败仍保留为失败行。实例分割和正确答案只由 evaluator 读取。

## 成本、预算和正式冻结

主要在线成本为单调墙钟上的观察/检索/提示与图像编码/模型请求/解析/接地时间，包含失败请求与修复，运动另计。原始 request usage 保留于事件流；缺失 token 计数不得猜补。内存目前采样全主机 `MemTotal-MemAvailable`，不宣称单模型显存。

开发 smoke 使用显式传入预算（默认 360 s）、20 次请求和 600 s 总墙钟上限。一个导航目标最多等待 120 s，Nav2 内部恢复受其行为树约束；当前 `navigation_attempts` 统计顶层目标发送次数，不等于所有内部恢复动作。

正式共享预算由 `evaluation/budget.py` 对完整 2×3×4 pilot 矩阵计算：所有运行包含失败，以线性插值合并计算 P90，乘 1.25，再向上取整到 30 秒并限制到 120–360 秒。只有算法已实现；实际数值未冻结。停止帧可见性阈值和其余起始参数同样需要在独立 pilot 确认可测性。

`configs/models.json` 中全部 profile 当前 `formal_ready=false`。既有 Flash-Next 共享服务只用于真实闭环 smoke；35B/27B checkpoint、精度、服务配置和资源测量尚未完成正式准入，不输出正式模型排名或低成本结论。


## 2026-11-08 底层参数与数据出口

RGB JPEG quality85、640×480；depth毫米16位PNG、同尺寸、0无效，原始32FC1米制保留。/camera/frame_info携带同帧时间、标识、内参和拍摄时map到camera变换。对接时按时间配对，不按消息到达顺序。

相对目标按 T_map_base × Rz(yaw_deg) × Tx(distance_m) 生成，Nav2结束后待速度稳定才发布completed。APF使用0.24m圆形轮廓，净空<0.30m触发、连续3帧≥0.40m解除；影响范围0.50m、退避限速0.08m/s和0.4rad/s、20Hz控制、1秒预测／0.05秒步长。scan墙钟超过0.5秒未更新则停止，恢复后仍等待新请求。无有效退避方向时blocked，不宣称任意场景均可脱困。

# 当前闭环契约

当前默认评价容器为 `csci5551-course-slim`，ROS 域 69，Webots 端口 1251。演示与评价分别启动普通 bridge 和 evaluation bridge。学生版按原帧的深度、内参与拍摄变换投影，保留八个工具、运动取消、独立停车和人工可见性评分。 参见[课程版用法](../README.md)。

以下为开发期间的历史记录。


## 2026-11-20 研究工具与六次复测

默认 Agno 工具已接入 `approach_target(object_id=...)` 与 `approach_target(image_id=..., bbox=...)`。两条入口共用 B3 规划和完整位姿执行，并通过原生观察工具登记停稳后的图像。查询视图采用 schema_version 2，完整碰撞几何由 ROS 读取。任务终态、确认图、接触、实际目标距离由评价端独立核对。最新开发结果为冰箱 2/3、电视 0/3。[运行结果](PHASE2_SPARK_RETEST_2026-11-20.md)

## 2026-11-19 Spark本机实测

已拉取队友c7d608c的策略／生命周期／恢复工具；本机增加两处兼容修复：识别Spark的无组织前缀模型别名，将开头的身份／进度／记忆文本按原顺序合并为一条system消息。三项T01真实诊断均未完成，正式实验仍未开始，详见[本机诊断](PHASE2_SPARK_DIAGNOSTIC_2026-11-19.md)。B3接近位姿未被当前AI导航工具调用，已出现物体中心被当作机器人目标的实际失败；全局重新规划／到点、入模JSON规模和失败后的状态反馈仍需联调。下文历史“待接入”应结合最新代码与PROGRESS阅读。

## 2026-11-18 删除客户端输出token限制

用户明确要求删除8192限制。当前本地联调profile为`phase2_openrouter_integration_v2`，客户端不发送`max_tokens`、`max_completion_tokens`或`max_output_tokens`，使用模型服务自身默认值及剩余上下文；40请求／1200秒总墙钟／720秒在线预算继续生效。下文六项已完成测试使用旧v1配置，原始请求、截断和失败记录保留，旧六项不表示已用新配置复测；当前新批次进度另记PROGRESS，联调profile和测试脚本按用户要求仅保留本地。

## 2026-11-18 真实模型开发联调

本批使用`.env`指定的OpenRouter／DeepInfra白名单Qwen模型，用户在明确数据发送内容、接收方和费用后授权继续，六项均已逐次独立复位、新会话、共用冻结profile完成。目标导航0／6成功：四项末次响应length截断后missing_finish，两项预算耗尽，六项均独立停车且0接触。36份实际请求的四图／四轮、工具配对和记忆注入审计通过；8192输出上限是含思考的工程默认，尚未经pilot验证。临时容器在最终停车／日志归档后清理，原始mode=research仅为非mock接口路径，本批不计正式12＋60。完整状态与证据见[真实联调报告](../PROGRESS.md)和[PROGRESS](../PROGRESS.md)。下文离线验收段落保留当时边界。

## 2026-11-18 一次有限脱困

`recover_navigation()`已接入默认工具，由模型显式选择。先停车、读取实际pose／扫描／最近失败，按现有车身扫掠选择侧向退出；全部侧向转向受阻且后方可走时，最多BackUp一次（≤0.30m、≤0.05m/s）并重测，随后最多一次Spin＋DriveOnHeading（≤0.40m），结束停车并返回新front图。内部步骤沿用任务预算、工具和运动分段审计，新图进入已有上下文。结果moved只代表实测平移，blocked／failed及部分动作均保留，不代替独立任务验收。三策略使用同一工具，原目标不自动重试；详见[工具契约](NAVIGATION_RECOVERY.md)，实际验证状态见PROGRESS。

## 2026-11-18 四图／四轮上下文已接入

结构化任务四种模式共用[上下文契约](CONTEXT_WINDOW.md)：每次实际HTTP请求只附最新成功观察组与同组最近投影，最多4张原生图片；保留最近4个完整决策轮次、成对tool_calls/results、原任务、skill／instructions及代码整理的实测进度。先裁剪历史，再计算并注入策略记忆，使完整语义不会被文字窗口静默截断。原始模型／工具日志、图片和ROS同帧RGB-D保留；图片按run／采集session／episode／唯一image_id／时间／位姿／尺寸／顺序审计。

开发模式和三研究策略各独立完成40个观察＋投影循环，共324次原生序列化请求，逐次图片≤4、决策轮次≤4；真实执行本地RGB-D保存／投影，模型／传感器边界为离线替身，未执行ROS运动。`bounded_image_history`接口能力已具备；契约预检通过不等于服务profile、运动执行或独立评分已通过真实联调。后续有限脱困见上节，小批模型实测待做；正式12＋60仍为0。以下早期缺口描述保留其当时含义。

## 2026-11-18 任务入口与三策略输入

当前 `start_task/astart_task` 已固定策略／快照、预算和终态，记录实际请求及独立cleanup停车。三策略共用当前RGB、公共几何和工具：task_only无先验语义，complete全量，selective当前房间＋top-1候选与必要连接。`query_room_memory` 的空查询／ID／关键词只在授权范围内返回，显式expand每次新增一个区域；进入新区域增加授权，任务内保留此前合法授权。研究调用即使复用session_id也不读取数据库旧历史。实际输入、记录ID与字节数逐次审计，详见[入口契约](START_TASK.md)和[策略契约](MEMORY_POLICIES.md)。

相关58项离线测试通过，完整公寓三份实际原生请求已捕获并核对。图像来自同一归档采集帧，传感器／模型响应为显式替身；无新增模型调用或真实导航。研究预检已具有policy_scope，仍缺bounded_image_history；四图／四轮历史、有限脱困和真实联调待完成，正式12＋60仍为0。以下带日期段落保留历史含义。

## 2026-11-15 空间记忆和研究底层

当前分支增加 [v2 数据与图像契约](SPATIAL_MEMORY_V2.md)、[B3–B5 接口](PHASE2_B345_HANDOFF.md)。native bridge 提供同帧 /camera/frame_info，工具保存唯一 image_id 对应的原尺寸 RGB-D 和采集变换；不会因此启用下文历史 APF 或独立压缩 topic。开发记忆查询能加载 v2 全量快照，尚不具研究策略权限。

共用几何入口提供 plan_approach／execute_goal_pose；评价端具备独占 scene reset、隐藏真值、进程预算监控和可重评分日志。完整 [x,y,yaw] 实际执行仍有超时；agent.runner 研究能力预检未通过。计划矩阵为 12＋60，已执行研究次数为 0；不要把底层 mock 或几何诊断当成正式策略实验。下文未更新的旧接口按其历史日期阅读。

## 2026-11-14 main整合后的当前入口

用户已要求整合队友34cedf3。当前main使用原生agent、sim_bridge／ros_client及native Nav2参数，入口为make robot-up后执行main.py；/set_motion_enabled由native bridge提供，速度链为Nav2→cmd_vel_nav→velocity_smoother→cmd_vel→bridge。代理工具通过run_ros_tool.py避免宿主同名Toolkit遮蔽ROS包。原始RGB-D和观察服务有效；下文第一阶段的压缩topic、RelativeGoal、robot/stop和APF不是此launch的活动接口。相关源码／测试仍保留，原整套栈见f7fc2de。活动研究world与官方原样附件分开保存，详见README与assets/sources.json。

## 历史契约与第二阶段计划

状态：开发实现；当前默认官方complete_apartment，参数尚未经过完整两模型pilot冻结。

2026-11-14第二阶段新增约定见[研究计划](plans/PHASE2_RESEARCH_PLAN.md)：用户已确认单模型三策略、已测34cedf3执行链及12＋60次运行规模，MCP后置。2026-11-18起实现[任务生命周期入口](START_TASK.md)：新增start_task/astart_task、固定快照、预算／请求和工具事件、确认图／停车帧区分及退出清理；旧开发调用仍返回RunOutput。三策略权限与最多4图／最近4轮上下文现已实现，真实联调与实验配置仍须验证。新阶段采用明确的单模型预算profile和默认人工可见性盲审，不能把下文历史ROS task_server的24项预算／64像素规则当作本阶段已经验收的能力。底层topic和main原型保留原实现，研究world／执行器版本需独立绑定。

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

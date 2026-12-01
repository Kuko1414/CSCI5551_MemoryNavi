# ROS 底层共同接口 v2

**当前入口说明（2026-11-15）：** 本页保留第一阶段独立 APF／压缩 topic 栈的契约。整合后的 native launch 没有启用该整套栈；新接入的同帧 `/camera/frame_info` 和图像 SDK 字段以[空间记忆 v2](../SPATIAL_MEMORY_V2.md)为准，研究几何／评估接口见[B3–B5 对接](../PHASE2_B345_HANDOFF.md)。不要同时启动两个速度控制者，也不要混用两版 frame_info 字段。

更新：2026-11-08（America/Chicago）。本版替换未实施的五个 `/agent/*` 服务方案。本方实现 Python 节点、topic、controller 与 APF；组员实现 MCP／AI 工具。代码已加入，验收状态以 [PROGRESS](../../PROGRESS.md) 和 [VALIDATION](../VALIDATION.md) 为准。

## 分工

本方：[ROS 底层计划](ROS2_SIM_PLAN.md)。组员：[MCP／AI 对接计划](MCP_AI_PLAN.md)。start_task、prompt／skill／tools、环视取图循环、pose_projection 和 check_occupation 的工具逻辑由组员负责。本方提供同帧传感器、相对运动和停止接口；不新增 agent_executor 或任务编排服务。

## 传感器与图像

| Topic | 类型 | 内容 |
|---|---|---|
| `/camera/image_raw/compressed` | `sensor_msgs/msg/CompressedImage` | 640×480 JPEG，quality 85，format=jpeg |
| `/camera/depth/compressed` | `sensor_msgs/msg/CompressedImage` | 640×480 16 位 PNG，format=png；单位毫米，0 表示无效 |
| `/camera/frame_info` | `std_msgs/msg/String` JSON | 同帧元数据，字段见下文 |
| `/camera/camera_info` | `sensor_msgs/msg/CameraInfo` | 原尺寸内参及采集时间 |
| `/camera/image_raw`、`/camera/depth` | `sensor_msgs/msg/Image` | 原始 rgb8／32FC1 米制深度，继续保留 |
| `/scan`、`/scan_raw` | `sensor_msgs/msg/LaserScan` | 三束中值过滤／原始 360 线雷达 |
| `/odom` | `nav_msgs/msg/Odometry` | 真值位姿与速度 |
| `/tf`、`/tf_static`、`/clock` | 标准 ROS 消息 | 坐标变换、静态外参与仿真时间 |

图像与雷达使用 BEST_EFFORT/VOLATILE；odom、clock、动态 TF 使用 RELIABLE/VOLATILE；静态 TF 使用 RELIABLE/TRANSIENT_LOCAL。像素尺寸不变，不做 resize/crop/padding。

frame_info JSON 字段：`image_id`、`layout`、`episode`、`observation_id`、`stamp:{sec,nanosec}`、`frame_id`、`width`、`height`、`rgb_format`、`depth_format`、`depth_encoding=16UC1`、`depth_unit_m=0.001`、`invalid_depth=0`、`camera_k`、`pose` 和 `map_to_camera`。pose 保存 frame_id、position[x,y,z]、orientation[x,y,z,w]；map_to_camera 保存 parent_frame、child_frame、translation 和 rotation，表示拍摄时相机在 map 中的位置与姿态。

image_id 格式为 `layout:episode:sec.nanosec`（纳秒九位）。RGB、depth、CameraInfo 和元数据按采集时间配对，不按网络到达顺序配对。元数据中保存拍摄变换，机器人转动后也不改用当前 TF。原浮点深度四舍五入为毫米，PNG 保留整数值；解码后乘 0.001 得米，0 转为不可测。该 PNG **没有 compressedDepth 专用头部**，直接使用 OpenCV IMREAD_UNCHANGED 解码。

ROS 订阅及解码示例：`python3 scripts/inside.py python3 /project/scripts/read_rgbd.py`。代码位于 [read_rgbd.py](https://github.com/Kuko1414/CSCI5551_MemoryNavi/blob/06a606accf1ca4cb3e392e6f4bf2075276532257/scripts/read_rgbd.py)。工具侧可在外部保存每帧数据；底层不维护任务历史或替模型选择图片。

## 相对目标与机器人状态

`/robot/relative_goal` 类型为 `room_memory_interfaces/msg/RelativeGoal`：

```text
string command_id
float64 distance_m
float64 yaw_deg
```

controller 按 `T_map_base × Rz(yaw_deg) × Tx(distance_m)` 计算 Nav2 目标。正转角为左转；(1,90) 表示当前左侧一米的目标，(0,60) 表示原地左转 60°。速度由 Nav2 生成，参数不是 m/s 或 rad/s。

`/robot/state` 使用 RELIABLE/TRANSIENT_LOCAL 的 String JSON，10 Hz 发布：

- `command_id`、`status`、`reason`、`goal_pose`、`last_request`、`feedback`。
- `pose:{frame_id,x,y,yaw,stamp}`、`velocity:{linear,angular}`；yaw 为弧度，速度为 m/s、rad/s。
- `image_id` 为最近收到的图像标识；`safety` 为底层状态；`motion_allowed` 表示可接收新目标。

status 为 idle、preparing、moving、settling、completed、failed、interrupted、rejected。完成 Nav2 后先停稳，再发布 completed。last_request 单独记录最新请求的 command_id 和 accepted/rejected，避免新请求被拒绝时覆盖正在执行的命令。一个目标完成后再发送下一个；避障、急停或已有动作期间的新请求不排队。

## 速度、停止和 APF

正常链为 `controller_server → /cmd_vel_nav → velocity_smoother → /cmd_vel_nominal → apf_controller → /cmd_vel → sim_bridge`。behavior_server 的恢复速度也进入 `/cmd_vel_nominal`。全部速度消息为 geometry_msgs/msg/Twist，只有 apf_controller 发布最终 `/cmd_vel`。

| Service | 类型 | 语义 |
|---|---|---|
| `/robot/stop` | `std_srvs/srv/SetBool` | false：取消正常运动，APF 仍有效；true：主动急停，连 APF 一起保持零速 |
| `/set_motion_enabled` | `std_srvs/srv/SetBool` | false：锁定急停；true：显式解除并等待新动作，不重放旧速度 |
| `/robot/prepare_motion` | `std_srvs/srv/Trigger` | ROS controller 内部使用；申请本轮正常运动许可，不能解除急停 |

`/safety/state` 为 RELIABLE/TRANSIENT_LOCAL String JSON，20 Hz：`mode`、`reason`、`min_clearance_m`、`motion_allowed`、`estop`、`recovering`、`stop_epoch`、`release_count`、`nominal_enabled`、`robot_radius_m`、`scan_age_s`。mode 为 stale_scan、estop、idle、normal、repelling、blocked。没有可测障碍时 min_clearance_m 为 null，scan_age_s 说明扫描是否新鲜。

净空采用 0.24 m 圆形轮廓；<0.30 m 触发退避，连续三帧新 scan 达到 0.40 m 后解除。APF 影响范围0.50 m，全周障碍共同参与；退避上限0.08 m/s、0.4 rad/s，1秒轨迹预测、0.05秒步长，候选不能降低当前最小净空。无可行方向或合力抵消时 blocked/零速。雷达超过0.5秒墙钟未更新则零速并取消正常动作；恢复扫描后仍等待新请求。主动急停优先级最高。

普通停止不等于任务完成。旧任务的取消收尾不关闭 APF；主动急停必须显式解除。机器人状态与动作终态由底层提供，AI 任务是否完成由队友维护。

## 环境与边界

默认场景为官方R2025a complete_apartment，官方16ms物理步长，RGB-D仍160ms、scan仍96ms采样。简化布局仅作历史回归；官方语义记忆与评分任务待适配。ROS 2 Humble、域55、Webots端口1235，Qwen沿用现有8011／8012服务；本轮不改模型服务配置。MCP仍使用指定 ros-mcp-server；其服务及 AI 工具由队友部署，本轮底层验收直接使用 ROS。课程容器已具备 rosbridge 软件；连接时使用本项目工作区环境、域55及独立9095端口，避免占用原项目9090。

`/evaluation/telemetry` 仅供验收／独立评分，不进入 AI 上下文。动态障碍与暂停 scan 的 `/test/*` 仅存在于显式 `--test-obstacles` 测试控制器，正常启动不提供这些接口。原 proposal 保留，正式三策略研究和双模型实验边界不变。

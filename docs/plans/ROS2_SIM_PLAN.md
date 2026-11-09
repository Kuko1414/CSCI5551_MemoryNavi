# Plan B：本方 ROS 底层实施与验收

更新：2026-11-08（America/Chicago）。统一接口见 [接口契约 v2](INTERFACE_CONTRACT.md)，队友任务见 [Plan A](MCP_AI_PLAN.md)。本轮用户已明确授权实际实施，包括必要停止和APF安全底层；旧的禁止安全代码说明不再限制这些明确要求。

## 本方交付

- rgbd_transport.py：在sim_bridge同步采样处发布同尺寸JPEG、毫米16位PNG、CameraInfo及拍摄元数据；保留原始RGB和32FC1。
- relative_motion_controller.py：订阅RelativeGoal、odom、TF和安全状态，生成Nav2目标，发布机器人状态与动作结果。
- apf_controller.py：唯一最终cmd_vel出口，处理普通停止／急停／运动许可，结合全周scan自动退避。纯数学与状态规则提取到apf.py，便于必要测试。
- 配置robot_runtime.yaml、RelativeGoal.msg、launch重映射、RosClient取消逻辑及可直接运行的订阅解码示例。

不实现start_task或AI工具循环，不替队友选择观察帧、计算任务意图或组织prompt／skill。

## 已确认参数

RGB／depth均640×480；RGB JPEG quality85；depth四舍五入为毫米并以16位PNG传输，0表示无效。图像与元数据共用采集时间，记录拍摄时map到camera变换。

机器人轮廓半径0.24m；净空<0.30m触发，连续三帧净空≥0.40m后解除；APF作用范围0.50m，速度上限0.08m/s、0.4rad/s；预测1秒，步长0.05秒；控制20Hz，scan超过0.5秒墙钟未更新时停止。主动急停始终零速，必须显式解除。

正常速度全部进入cmd_vel_nominal，APF唯一发布cmd_vel。导航取消不关闭APF。自动退避结束后停车等待新命令，不恢复旧目标。候选动作检查全部扫描点和机器人圆形轮廓；无有效方向时保持blocked。

## 建设与验收顺序

1. 更新进度、研究边界和协作契约，移除尚未实施的 /agent/* 任务服务设计。
2. 构建三个ROS包；测试相对坐标变换、APF前后障碍／侧墙／急停／阈值滞回，以及JPEG／PNG往返和相机拍摄变换。
3. 启动真实Webots，检查压缩图像同帧配对、640×480尺寸、深度误差≤1mm，确认cmd_vel唯一发布者。
4. 实际完成前进、60°原地转向及组合相对目标；完成状态必须在停稳后给出。
5. 用显式测试控制器插入真正可碰撞的Webots障碍物，验收前方突现、前后夹障、侧墙、墙角、窄通道、退避中急停、旧正常速度和scan中断。

## 完成标准

每项有实际topic、pose、净空、最终速度及接触记录；失败尝试保留。压缩数据误差满足要求、相对运动真实完成、APF不会因正常速度或导航取消被覆盖、主动急停保持零速、恢复只允许新动作，且已测场景无接触，方可标记本轮底层验收完成。

当前标准启动：`make robot-up`，默认官方complete_apartment。官方基础复测用check_apartment.py，真实证据见VALIDATION。下述夹具命令只用于历史Layout A回归：测试夹具启动：`python3 scripts/project.py up --layout layout_a --robot-only --test-obstacles`。已有Webots时先重启课程容器，再使用resume及相同参数复用图形进程。实测：`python3 scripts/inside.py python3 /project/scripts/check_infrastructure.py --phase all --output /project/results/infrastructure/<新运行名>`。

测试夹具只用于验收，不加入正常sim_bridge。原始记录位于results/infrastructure，当前完成状态见PROGRESS与VALIDATION；测试计划不是通过证据。

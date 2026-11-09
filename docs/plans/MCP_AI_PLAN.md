# Plan A：组员负责 MCP 与 AI 工具

更新：2026-11-08（America/Chicago）。本版替换旧十工具／五服务设计。统一数据名称和语义见 [底层接口 v2](INTERFACE_CONTRACT.md)，本方工作见 [ROS 计划](ROS2_SIM_PLAN.md)。

## 组员负责的内容

组员负责 start_task、status 内的 prompt／skill／tools、Qwen原生工具循环、MCP封装，以及下面的工具逻辑。本方提供ROS数据与controller，不实现另一套AI任务框架。

| AI 工具 | 使用的底层能力 |
|---|---|
| start_task(prompt/skill/tools) | 组员自己的 agent 入口；底层无需新建对应任务服务 |
| get_observation(n) | 订阅压缩RGB／depth／frame_info；通过相对目标每次转60°取图，结束后回到起始朝向 |
| publish_velocity(linear,angular) | 映射为 /robot/relative_goal 的 distance_m、yaw_deg；参数为米／度 |
| stop(emergency=false) | /robot/stop；true保持急停，false停止正常运动 |
| get_task_status | 将组员的任务状态与 /robot/state、/safety/state、最近图像合并 |
| pose_projection(x,y) | 使用所选帧的深度、CameraInfo、拍摄变换；多帧时必须绑定图片标识 |
| check_occupation | 使用 /scan 和TF，在Python中汇总周围空旷区 |

本轮不要求增加 navigate(object_id)、retrieve_more 或通用 execute/end_task 工具。记忆策略实验后续接入。

## 对接顺序

1. 安装指定 ros-mcp-server，连接课程ROS域55的rosbridge／rosapi；组员电脑继续使用个人凭据访问Qwen 192.168.8.140:8012/v1。
2. 使用共同契约订阅压缩图像、CameraInfo、frame_info、odom、scan、TF和状态；参考本方 read_rgbd.py 完成解码。
3. 封装相对运动和停止：每个目标填唯一command_id，按robot/state等待完成或中断；不要把接受请求当成完成运动。
4. 实现6张／60°的环视skill，正常结束回正；停止或APF中断后不继续执行剩余转向。
5. 接入Qwen工具调用，先运行“观察→选方向→相对移动→停车汇报”。压缩图像不作为文本base64送入模型；depth用于代码计算。

## 组员的完成标准

- 可以从组员设备订阅一组同采集时间的压缩RGB、depth、CameraInfo和frame_info，并按毫米单位正确解码。
- 相对运动请求能获得对应command_id的真实完成／失败／中断结果；急停期间不能继续移动。
- APF期间的新动作被拒绝，组员根据motion_allowed等待新动作机会，不自动重放旧命令。
- 通过图像标识查询历史观察时使用拍摄变换，而非当前TF；能区分机器人状态与AI任务状态。
- 完成一条真实环视、移动、普通停车的闭环；另验证主动急停及显式解除。

保留模型原始响应、tool_calls、MCP记录和运行结果，区分mock和真实仿真。start_task等工具实现与测试由组员交付，不作为本方底层完成的前置条件。

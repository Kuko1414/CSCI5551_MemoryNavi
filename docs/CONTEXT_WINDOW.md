# 四图与四轮上下文

更新：2026-11-18。结构化入口 `start_task/astart_task` 的 development、task_only、complete、selective 共用同一上下文规则，保留单个原生Agno Agent和OpenAILike。旧交互式入口及无研究参数的旧 `run_task/arun_task` 不因此改写。

## 实际发送规则

公开异步客户端的HTTP适配层先整理图像／文字，再注入策略授权的[记忆JSON](MEMORY_POLICIES.md)，最后序列化真实请求并重算Content-Length。整理只作用于本次发送副本；原始响应、工具事件和图片仍完整留档。

| 内容 | 保留规则 |
|---|---|
| 系统身份、skill、操作者instructions | 保留 |
| 原任务及初始观察元数据 | 固定保留；初始观察明确标为initial |
| 文字决策历史 | 最近4个完整assistant决策轮次，以及各轮全部工具结果和后续文字 |
| 当前进度 | 工具／请求计数、移出轮次数、最后实际pose、最近导航结果、运动代数和当前观察ID |
| 原生图片 | 最新成功观察组（1张front/side，或2张doorway）＋该组最近一次投影的2张图片 |
| 先验语义记忆 | 由固定策略独立注入，不因文字裁剪而静默截断complete |

一个决策轮次从assistant消息开始，包含该消息的所有tool_calls、全部对应tool结果，以及该轮后的附加文字；多个工具属于同一轮。裁剪按整轮进行，不按消息条数截断，也不留下孤立tool结果。任务指令不会随旧轮次删除。

图像整理移除SDK历史中的旧图片和已无附件的媒体提示，再以原生 `image_url` 字段提供唯一的 `current_images` 用户消息。每张图的文字引用包含run_id、采集session／episode、observation_id、全局image_id、timestamp、拍摄pose、相机frame_id、实际尺寸、1起始的image_order、variant和JPEG哈希。原始RGB仍为640×480 JPEG quality85；裁图尺寸由原图ROI确定。深度不输入模型。

新成功观察立即替换整个观察组并清除旧投影。最新组内任意一帧的投影均可提供标框图与裁图；再次投影替换此前的两张，数量不累积。相同episode中旧帧的投影仍可按原有工具规则计算，但其图片不取代最新观察组。取图失败不删除最后成功观察。相同RGB字节或相同数字observation_id不合并不同采集session／episode的帧。

最新观察组可在多次纯文字／记忆查询之后继续附带，即使取得它的那一轮已移出4轮文字历史；每张图仍附完整来源引用。运动后图像仍代表原拍摄时刻，不能当作新位置的观察。skill要求运动后重新观察／投影；已有finish确认的运动代数与episode检查继续有效。

`task_progress` 由代码整理测得状态，不引入第二个模型，不生成隐藏任务答案或代替模型完成判断。模型在每次决策中保留简短剩余步骤与失败分支；较早的全部模型文字可从原始响应重查，在线不无限拼接旧推理。

## 归档和计量

- `requests/`：整理后实际发送的完整请求，保留图片原生字段。
- `responses/`、`tools/`、`events.jsonl`：完整模型响应与工具结果，不随在线裁剪删除。
- `images/<sha256>.jpg`：取得的原图、标框图、裁图；相同字节可共用文件，帧身份单独记录。
- `context/requestNNNN.json`：整理前后消息数、可用／保留轮次、移除的SDK图片数、实际图片引用、完整保留的tool_call IDs和本次进度。
- `memory/`：在裁剪后的实际历史上计算记忆JSON字节数与记录ID；API原始usage另存，不以字节估算tokens。

同帧RGB、米制浮点深度、内参和采集变换仍在ROS的不可变FrameStore中保存，见[空间记忆v2](SPATIAL_MEMORY_V2.md)。投影使用该原始深度与采集位姿，标框／裁图由同一父帧生成。宿主上下文只接收引用与JPEG，不能据请求裁剪删除FrameStore的原始资源。

上下文整理耗时计入在线预算的 `context_window` 分段；40次请求／1200秒墙钟／720秒在线的任务默认预算不变。`bounded_image_history` 能力已接入；接口预检通过仅表示运行契约完整，不证明运动执行、服务配置、任务或独立评分已通过真实联调。

## 验证边界

`tests/test_context_window.py` 通过原生Agno／OpenAILike与本地HTTP替身运行，ROS传感器边界用合成RGB-D替代；真实执行本地FrameStore编码／保存、同帧深度投影和裁图，不用伪造的距离结果。四种模式分别新Agent／新任务，上一项返回并收尾后才开始下一项。

每组40个观察＋投影循环：交替front／doorway，各帧RGB与深度不同，累计81次实际序列化请求；测试单独显式设置90次请求上限，避免把80次工具交互挤入默认40次预算。生产默认值不变。逐次核对图片≤4、文字轮次≤4、tool_calls/results配对、Content-Length、图像哈希／尺寸／时间／帧ID、投影父帧、真实深度与计算距离，以及全部原始资源留档。

另测多工具整轮裁剪、观察组移出文字历史后仍可见、错误取图、旧帧投影、重复投影替换，以及相同RGB／数字帧号但不同采集session的身份。所有结果属于离线开发验收，远程模型调用／ROS运动／正式研究运行均为0。最终数量和证据见[PROGRESS](../PROGRESS.md)。

最终 **74 passed、0 skipped**：上下文专项6项、相关回归67项、全量记忆／裁剪后审计交叉检查1项。四种模式共324次原生序列化请求，保留243组原始RGB-D；记忆交叉检查另有9次本地替身请求。证据为 `results/context_window_20261118/` 的三份最终测试XML（projection／regression／memory_audit）、`context_verification.json`及各cases目录。测试通过预加载容器已有ROS侧系统NumPy／OpenCV，再加载Agno CPU依赖运行；较早目录setup失败和ABI冲突跳过记录保留，不计作通过。

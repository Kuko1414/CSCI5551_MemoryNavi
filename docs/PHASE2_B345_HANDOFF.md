# B3–B5 底层交付与队友接口

更新：2026-11-15。用户要求能实现的底层先完成，AI skill／tool 不足的部分交队友补充。本轮没有请求 Qwen 生成，没有运行 12＋60 次实验，也没有替队友实现三策略。[数据与图像入口](SPATIAL_MEMORY_V2.md)和[验证结果](PHASE2_B345_VALIDATION.md)需一起阅读。

用户同日进一步收敛范围：只做直接推进导航、记忆策略和实验的内容，不扩展通用校验／安全框架。下述接口用于两人协作；全场景对象审核、全部门口实走和无关bug不作为开始接入的门槛。已有局限如实记录，在实际任务遇到时处理。

## 先开始接入

代码分支为 `work/phase2-memory`。队友从该分支派生自己的agent分支，或将它合入已有工作分支；本次没有合并main。

1. 拉取代码并执行 `uv sync --locked`。
2. 按[数据安装命令](SPATIAL_MEMORY_V2.md#文件与加载)下载本次预发布的RGB-D附件并安装；Git本身不包含真实大图像。
3. 先接快照查询、三策略上下文和图像组，再接本页的研究runner事件／终态；不需要等待本方解决全部运动诊断。

本次附带14个任务和72个计划槽位，但未运行模型实验。`execute_goal_pose`的实际运动失败仍由本方继续排查；完整目录审核、剩余门口实走不是队友开始接入的前置条件。

## 1. 已提供的底层

| 内容 | 入口 | 当前能力与边界 |
|---|---|---|
| B3 共用几何接地 | `spatial_memory/approach.py`、ROS `approach_backend.py` | 对象 AABB／当前图像深度点生成 `[x,y,yaw]`；矩形轮廓、地图及 live Nav2 规划检查；视锥只是可见性候选 |
| B3 执行与停止 | `scripts/robot_geometry.py` | 完整 PoseStamped 交给原生 Nav2；停止／取消／新静止帧；不新增速度控制器 |
| B4 任务与答案 | `evaluation/phase2/tasks.json`、`answers.private.json` | 4 pilot＋10 comparison，固定起点与版本；答案只供 evaluator |
| B5 场景复位／真值 | ROS `evaluation_bridge.py` | 单独评价 controller，恢复物体／门状态；发布真实目标边界、图像索引、路径和接触 |
| B5 运行／计量 | `evaluation/run_native.py`、`runner.py`、`supervisor.py` | 能力预检、独立进程看门狗、40 请求／墙钟与在线预算、事件／usage、退出停车 |
| B5 独立评分 | `evaluation/scoring_v2.py` | 匹配 session／episode／确认帧／停止帧；距离、停稳、接触、预算；可见性保持待人工复核 |

`matrix_v2.py` 和单模型预算计算器也已提供；这只是 B6 的准备，盲审组织、完整实验和最终统计仍待做。

## 2. 队友包装的几何工具

JSON stdin 入口在 ROS 环境执行，stdout 只返回 JSON。宿主可通过 `evaluation.ros_io.RosIO` 调用。路径、container、snapshot 和 policy 均由操作者配置，不能作为任意模型工具参数。

```python
from evaluation.ros_io import RosIO

io = RosIO("csci5551-room-memory")
# 记忆工具只把已授权对象的 geometry.aabb 传入，不把 evaluator 答案传入。
plan = io.call({"operation": "plan_approach",
                "target": {"aabb": authorized_object["geometry"]["aabb"],
                           "source_ref": authorized_object["id"]}})
# Task-only 从当前真实 RGB bbox 获取同帧深度点，同样进入共用几何逻辑。
plan = io.call({"operation": "plan_approach",
                "target": {"image_id": image_id, "bbox": [400, 400, 600, 600]}})
if plan["status"] == "ready":
    motion = io.call({"operation": "execute_goal_pose",
                      "goal_pose": plan["goal_pose"], "wall_timeout_s": 180})
```

- `plan_approach` 返回 `status`、完整 `goal_pose`、路径、候选／拒绝依据及 world 哈希；`ready` 仅表示该时刻通过规划检查。
- `no_geometry`、`no_view_candidate`、`no_free_pose`、`no_path` 是有范围和预算的失败，不能翻译成“整个世界不可到达”。默认最多检查 8 个候选、30 秒；缺 Nav2 时不能伪造可执行路径。
- 当前矩形轮廓为 ±0.1766／±0.125557 m，加 0.01 m padding；不是历史 APF 的圆形轮廓。
- `execute_goal_pose` 保留最后朝向，返回真实位姿／误差／Nav2 状态；只有状态成功且 XY≤0.03 m、yaw≤0.05 rad 才 `arrived=true`。现在仍有实际收敛失败，工具必须如实返回。
- `motion_wall_seconds` 用于实际动作段计时；`overhead_wall_seconds` 仍计在线成本。异常退出没有测到的动作时长不能猜补。
- `check_connection` 验证路径确实穿过指定门口，绕行成功不算该连接通过。规划成功也不设置 `live_verified=true`。
- `reset`、`check_connection` 属于操作者／评价端操作；不向 agent 开放复位或读取隐藏实例。

队友的 skill 负责：根据工具结果选择观察／小步接近／重新规划；执行后取得新图并确认目标；回正失败读取真实朝向；无法可靠继续时明确 incomplete。`start_task`、prompt、语义目标选择与观察循环继续由队友负责。不要用 skill 宣称物理不可达已解决，也不要在三策略间更改运动参数。

## 3. 研究 agent 接口

当前 `agent.runner` 未通过预检，研究运行器会在复位机器人或请求模型前返回 `agent_contract_not_ready`。本方不通过写一个永远通过的 capability 声明绕过缺失实现。

队友实现异步入口（保留旧开发入口）：

```python
RESEARCH_CAPABILITIES = {
    "policy_scope", "snapshot_pin", "bounded_image_history", "structured_terminal",
    "phase_events", "model_usage", "cooperative_cancellation",
}
EXECUTION_KIND = "real"
MODEL_BASE_ID = "Qwen/Qwen3.6-35B-A3B"

async def arun_task(task, *, policy, snapshot_id, run_id, session_id,
                   limits, event_sink, artifact_dir):
    # 实现后再声明上述能力。调用 event_sink(...) 是同步的，预算异常必须向外传播。
    ...
```

`limits` 是 dict：`max_requests=40`、`wall_seconds=1200`、`online_seconds=720` 是当前开发上限；正式在线预算以后由完整 12 项 pilot 计算。run_id 也作为新 session_id，避免跨任务遗留历史。真实后端必须提供部署身份与实际请求证据，声明本身不证明策略隔离或模型身份。

返回 JSON 至少包括：

```json
{
  "status": "completed",
  "termination_reason": "explicit_finish",
  "requested_finish": true,
  "confirmation_image_id": "img_<session>_e<episode>_o<id>",
  "stop_observation_id": 123,
  "last_motion_end_sim_time": 45.12
}
```

允许 `completed|incomplete|failed|cancelled|budget_exhausted`。完成必须来自真实 finish-stop；确认图必须是模型实际看过的图，不能用停车后的新帧冒充。没有运动的任务也要给出可验证的初始静止时间。不要从自然语言“完成了”推断成功，不要将 finally 的 `cleanup_stop` 转成主动完成。scope 字段若返回，必须与操作者注入的 policy／snapshot／run／episode 一致。

## 4. 事件、成本与取消

`artifact_dir` 保存实际序列化请求／响应、记忆视图和工具结果。路径通过事件引用；不得保存 Authorization、key、.env 内容或把 base64 复制成文字上下文。

```python
event_sink({"event": "phase_start", "phase": "retrieval", "operation_id": "r1"})
# 记录检索／组装／编码等真实工作。
event_sink({"event": "phase_end", "operation_id": "r1"})
event_sink({"event": "model_request_started", "request_id": "q1",
            "request_path": "requests/q1.json", "image_ids": [image_id]})
# 必须在发 HTTP 前计数；失败、修复和重试都占请求预算。
event_sink({"event": "model_request_completed", "request_id": "q1",
            "usage": response_usage, "response_path": "responses/q1.json"})
event_sink({"event": "phase_start", "phase": "motion", "operation_id": "m1"})
# 执行原生动作；记录实际运动等待耗时，而非整个 subprocess 耗时。
event_sink({"event": "phase_end", "operation_id": "m1",
            "execution_seconds": motion_wall_seconds})
```

除 `motion`／`settling` 的实测时间外，其余任务墙钟都计入在线成本，包括加载、观察传输、工具包装和失败请求。运动／静置重叠用区间并集，不重复扣除；不允许同时把模型请求或检索包在运动阶段里。动作结束事件漏掉 `execution_seconds` 时保守计入在线成本；未闭合阶段使返回结果失败。usage 缺失保持缺失，不能填零当实测。

协作取消必须关闭 HTTP 流、终止正在执行的工具并请求 ROS 停车。父进程额外监控请求循环卡住／预算到期，终止 worker 进程组后独立停车；退出停车单列。ROS 记录器每秒采样 `/proc/meminfo`，它是整机系统内存，不是单模型显存测量。

## 5. 评价启动与命令

先让 native Nav2 使用已测配置；评价时用 `python3 -m room_memory.evaluation_bridge --snapshot ... --answers ... --ros-args -p layout:=complete_apartment` **替换同一 Webots 的普通 bridge controller**，不可同时启动两个。它发布 `/evaluation/state`（ready／baseline_mismatch）、`/evaluation/scene_truth`；正式 agent 和检索器不得订阅这两项或读取 `answers.private.json`。目前 Docker bind mount 的路径隔离不是安全沙箱，访问约束仍需 A3 的实际查询／工具权限及请求审计。

```bash
uv run --locked python -m evaluation.run_native check --backend agent.runner

# 底层诊断：不用模型、不算研究成功；需要运行中的评价 controller + Nav2。
uv run --locked python -m evaluation.run_native geometric \
  --task T01 --container csci5551-room-memory --output results/geometry_T01

# 队友接口完成后的一项研究联调；本轮未执行。
uv run --locked python -m evaluation.run_native run --backend agent.runner \
  --task T01 --policy selective --output results/research_T01

# 独立重评分：不覆盖原报告。visibility JSON 必须绑定 image_id 和 object_id。
uv run --locked python -m evaluation.run_native rescore --run results/research_T01 \
  --visibility results/review.json --output results/rescore_T01.json
```

评分要求：正确目标实时水平边界距离≤0.75 m；确认至主动停止间速度≤0.025 m/s、角速度≤0.08 rad/s；整轮零接触；无预算退出；最后运动不晚于确认帧。可见性输入 `{image_id, object_id, status: visible_correct|not_visible|unverifiable}`，几何合格而没有审核时为 `pending_visibility_review`。完整双人匿名审核组织属于 B6，当前重评分接口不能冒充已经执行了盲审。

## 6. 对接验收清单

1. 用合成快照验证三策略真实入模、查询权限、top-1／扩展；更改 evaluator 答案不影响 agent 输入。
2. 40 次观察／投影链每次最多 4 张当前组图片，记录实际 image_id；旧帧不能混入新组。
3. 完成、无 finish、SDK 错误、超时和取消均返回结构化终态，使用新图确认；保存 raw usage。
4. 用共用几何函数和原生执行器做一轮真实联调，记录失败／恢复；不以全部导航成功作为开发门槛。
5. 核对pilot实际使用的起点、目标可见性和必要通路后冻结对应任务／profile；运行完整12 pilot才计算正式预算，之后执行60次对照。其他对象／连接的问题不阻塞当前联调。

现有 `RoomMemoryTools` 全量读取是开发便利，不能算 complete 策略每次全量入模，更不能用于 task_only 的先验查询。队友 A1–A6 的实现与这份底层交付分开验收。

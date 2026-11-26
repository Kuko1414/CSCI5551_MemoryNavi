# 三策略实际输入与查询权限

更新：2026-11-18。`work/phase2-memory` 已接入三策略与任务级授权视图；后续已完成[最多4图／最近4轮上下文](CONTEXT_WINDOW.md)，接口预检包含 `bounded_image_history`。本页保留输入和权限开发验收，不代表真实模型导航或正式实验完成。

## 调用方式

```python
from agent import start_task

result = start_task(
    "Find the refrigerator, approach it, confirm it in the current image, and stop.",
    policy="selective",  # task_only / complete / selective
    snapshot_path="memory/complete_apartment/snapshot_v1",
    limits={"max_requests": 40, "wall_seconds": 1200, "online_seconds": 720},
)
```

```bash
uv run --locked python main.py "Find the refrigerator and stop after confirming it." --policy selective --snapshot-path memory/complete_apartment/snapshot_v1
```

三策略均先取得一次当前 front RGB 和实际 pose，以公共区域几何确定当前位置，再启动同一个原生 Agno Agent。RGB 走原生 `images` 字段，深度不进入模型。快照只加载／校验一次，策略与版本由操作者固定。未知策略失败为 `invalid_policy`；研究策略要求 v2 快照。先按[数据说明](SPATIAL_MEMORY_V2.md)补装完整公寓图像。

`development` 保留旧全量查询，不能当作研究对照组。每次研究调用都创建新 Agent，关闭数据库历史读取；即使显式复用 `session_id`，也不能导入旧策略的语义或图片。任务生命周期和停车记录见[START_TASK](START_TASK.md)。

## 统一输入

每次请求在开头的 system 消息中包含一个 `<room_memory>` 块。在线视图 `schema_version=2` 取自固定快照，使用短坐标和语义字段。原始碰撞几何、采集变换和证据供 ROS 和评分使用。已安装的快照在任务启动时读取 JSON，完整包校验在安装时执行。

| 字段 | 含义 |
|---|---|
| `policy`、`snapshot_id` | 本次固定的策略与快照 |
| `memory_view_id` | 除该字段外的当前 payload 内容哈希，前20位 |
| `current_room_id` | 当前 pose 对应的公共区域ID；无法定位为 null |
| `selected_room_ids` | 已授权的房间，稳定排序 |
| `has_more` | selective 是否仍有可显式扩展的房间 |
| `public_geometry` | 公共区域 ID、门的两侧接近位置和观察点 |
| `semantic_memory` | `rooms`、`connections`、`unassigned_objects` 三个数组 |
| `named_object_candidate` | 当前授权记录中唯一匹配任务名称或别名的候选 ID、名称和房间。无记忆组及无唯一匹配时省略此字段 |

| 策略 | 先验语义输入及查询范围 |
|---|---|
| `task_only` | 三个语义数组为空；仅公共几何、当前RGB与任务内观察；不运行语义排名 |
| `complete` | 全部房间、全部对象（含未分配对象）与全部语义连接 |
| `selective` | 当前房间＋top-1候选房间，及从当前位置连接到已选房间所需的通用拓扑边 |

连接可经过未授权区域，但不附带中转区域的房间记录和物体清单。对象关系指向未授权对象时被过滤。进入新区域后授予该区域；此前合法获得的授权在本任务内保留，使历史中的合法记录与当前权限一致。所有区域均授权后，包含未分配对象和剩余连接。历史证据图片只保存在快照，不随记忆 JSON 自动输入模型。

## 检索与显式扩展

共用 `spatial_memory.memory.MemoryStore/MemoryView`，保留旧 ROS 研究模块的导入接口，避免维护两套策略。名称／别名忽略大小写、合并空白；中文允许子串匹配，Latin 名称按词边界匹配。显式房间名称限制候选，更具体的长名称优先；随后按对象名称匹配、属性匹配、room_id 排序。属性来自既有快照，未知值不补写。

默认 `top_k=1`。当前房间之外没有匹配时，不偷偷加入其他房间；可沿公共几何探索。`query_room_memory(expand=True)` 每次最多新增一个房间：先取尚未授权的正匹配，耗尽后按当前 pose 到公共 waypoint 的直线距离、room_id 排序。它不是任务答案或可执行最优路线。

```python
query_room_memory(kind="object", query="fridge")
query_room_memory(kind="room", record_id="r3")
query_room_memory(kind="room", expand=True)
```

研究模式的房间查询返回区域 ID、观察点和授权范围内的对象 ID。按对象 ID 检索可获得其名称、属性及关系。用 `approach_target(object_id=...)` 接近已知目标，或传入当前图像的 `image_id` 和原图 0–1000 坐标框。工具会规划落脚点、执行完整位姿并返回新的前视图。

工具返回 `policy`、`snapshot_id`、`memory_view_id`、`selected_room_ids`、`has_more` 和实际 `semantic_record_ids`；`semantic_counts` 只统计当前授权记录。显式扩展另返回 `added_room_id` 和状态（`expanded`、`no_more_rooms` 或 `policy_disallows_expansion`）。

## 实际请求审计

任务工件目录新增：

- `memory/requestNNNN.json`：实际插入请求块的 canonical JSON，字节完全对应。
- `memory/requestNNNN.audit.json`：当前记录ID／字节数、历史记忆查询 JSON 字节数、合计字节数及整段上下文记录ID。
- 初始检索／查询／位姿更新审计：候选排名、授权变化；扩展保存扩展前顺序、实际 pose、新增房间及返回ID。

查询结果通过原生 `ToolResult` 的 JSON 文本返回，避免 Python dict repr 混入工具历史；直接 Python 查询仍返回 dict。API 原始 usage 继续单独保存，JSON 字节数不估算为 tokens。工件不记录凭据或请求 headers。

## 11月18日旧视图的输入实例与验收

已补装发布包并校验快照 `0ccffe17f2f1a08721e3`：8区域、194对象、7连接、240组RGB-D，其中37个对象有已审核视觉证据。目录完整不表示所有对象均逐一视觉审核。

用同一找冰箱任务、r6中同一归档RGB及其拍摄pose，通过生产 `astart_task` 捕获三份实际原生 HTTP 请求。每项返回并收尾后才启动下一项，分别新Agent／session；除记忆块外的消息、图像、工具与模型设置完全相同。

| 策略 | 语义房间／对象／连接 | 记忆JSON字节数 |
|---|---|---|
| `task_only` | 0／0／0 | 71,031 |
| `complete` | 8／194／7 | 352,117 |
| `selective` | 2（r3、r6）／75／2 | 177,659 |

这些字节数包含共同公共几何。全量记录已逐项与快照比较；选择性未授权对象关系、保存JSON与请求块、审计字节数及同图像哈希均核对通过。

本轮按用户要求只提交实现与接口文档；生成这些请求的离线测试脚本、HTTP／传感器替身及原始工件仅保留本地。输入图片来自真实历史采集，响应为本地替身，终态 `incomplete/missing_finish`，不作为真实导航或模型usage证据。

最终相关回归 **58 passed（69.33秒）**：同快照三视图、检索和逐次扩展、猜ID等越权路径、跨房间关系过滤、修改隐藏答案不改变输入、真实SQLite旧会话隔离、原生HTTP请求／历史JSON审计，以及任务生命周期、快照交接与研究runner／看门狗。证据为 `results/memory_policies_20261118/verified_tests.xml` 和 `verified_cases/`。均为离线开发验证；远程模型调用和真实导航次数为0。

本节三份请求属于上下文整理接入前的输入验收证据；记忆格式与权限规则继续沿用。后续上下文整理及验证见[上下文契约](CONTEXT_WINDOW.md)。有限脱困三个真实场景与六项逐次复位的模型联调现已执行：实际请求权限审计通过，六项目标导航成功0／6，详见[联调报告](../PROGRESS.md)。正式12＋60研究运行仍未开始。

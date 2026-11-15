# 空间记忆与图像入口 v2

更新：2026-11-15。这是 `work/phase2-memory` 的实现说明；当前结果与限制见 [B3–B5 验证](PHASE2_B345_VALIDATION.md)。原生 Nav2、模型服务及研究 world 沿用整合后的 main。

## 数据交付

`memory/complete_apartment/snapshot_v1/CURRENT` 指向 `versions/0ccffe17f2f1a08721e3`。本版包含 8 个区域、194 个语义对象、7 个连接候选、24 个公共几何观察点、240 组真实 RGB-D。37 个对象及 8 个区域具有逐图核验的证据；其余对象保留几何／来源和证据状态，不冒充已全部视觉确认。

目录来自完整场景的语义 PROTO 清单，先建立目录再选任务。Television、ComputerMouse 等底层类型为 Robot 的独立物体也纳入；项目机器人、墙／地板、4 个通用 SolidBox 结构体不当语义对象。16 个对象没有可用碰撞体（灯／植物），明确标记 `geometry.status=unavailable`。

区域沿用场景的 8 个地板区域，不等同于按每面墙分割的建筑房间；例如走廊区域包含部分卫浴隔间。公共几何只有 `r0…r7`、边界和几何点，没有房间用途或对象标签。连接包括 5 个跨区域门和 2 个地图开口候选，4 个仍需复核；**全部 `live_verified=false`**，不能把相邻区域或规划路径当作已实走的门口。

视觉标注来自助手逐图检查，非两名成员盲审实验结果。`evidence.json` 的 `review_status` 是逐图依据；对象层的 `pending_visual_review` 是较粗的未证实状态，也可能包含已看过但未看清对象的候选图。现阶段不据此声称全目录完整可见。历史证据图片保存离线，不默认放进模型请求。

## 文件与加载

| 文件 | 作用 |
|---|---|
| `manifest.json` | schema、内容版本、world／map 哈希、完整文件校验和、覆盖数量 |
| `baseline.json` | 来源提交、world／地图／Nav2 配置哈希、米／弧度／xyzw 约定、原生矩形轮廓 |
| `rooms/r*.json`、`unassigned.json` | 房间和对象记录；对象坐标是物体位置，不是机器人落点 |
| `topology.json` | 门／开口几何、两侧接近位置和检查状态 |
| `geometry.json` | 无语义公共几何；副本在 `assets/maps/complete_apartment.public_geometry.json` |
| `registry.json` | 离线对象与 Webots 场景节点的来源映射，供导出与 evaluator 使用 |
| `evidence.json`、`evidence/images/<image_id>/` | 图像索引、审核记录、同帧 RGB／深度和元数据 |

共用实现为 [spatial_memory](../spatial_memory/)，无 ROS／Agno 导入依赖；JSON Schema 在 [schema.json](../spatial_memory/schema.json)。宿主先 `uv sync --locked`，ROS 使用容器里的系统 Python。ROS 构建不把根目录 SDK 当作可被 colcon 删除的绝对 package_dir；容器通过 `/project` 的 `PYTHONPATH` 使用同一份 SDK。

```python
from spatial_memory import Snapshot

snapshot = Snapshot("memory/complete_apartment/snapshot_v1",
                    snapshot_id="0ccffe17f2f1a08721e3")
room = snapshot.rooms["r0"]
objects = snapshot.objects
# 此实例固定解析后的版本；CURRENT 后续变化不改变本次任务的数据。
```

SDK 校验 manifest 身份、文件哈希、未知引用、证据文件、公共几何语义泄漏和路径。发布先完整写入临时目录并校验，最后原子切换 CURRENT；中断不覆盖旧版本。v1 简化布局仍可加载。

**Git 只保存源码、JSON 和小型合成 fixture。** 全量真实 RGB-D 通过校验包交付；新 clone 必须安装数据包，不能仅凭 JSON 宣称快照已完整加载。本机包为 `results/handoff/complete_apartment_b1b2_20261115.tar.gz`，SHA-256：

```text
141abc3afaaae61161331c553e0457ba5f7abe914ef5450d37fb13dbdf86bc7d
```

```bash
gh release download phase2-handoff-20261115 \
  --repo Kuko1414/CSCI5551_MemoryNavi \
  --pattern 'complete_apartment_b1b2_20261115.tar.gz*' --dir results/handoff
uv run --locked python scripts/spatial_memory.py install \
  results/handoff/complete_apartment_b1b2_20261115.tar.gz \
  --sha256 141abc3afaaae61161331c553e0457ba5f7abe914ef5450d37fb13dbdf86bc7d \
  --root memory/complete_apartment/snapshot_v1
uv run --locked python scripts/spatial_memory.py inspect memory/complete_apartment/snapshot_v1
```

数据包随[本次私有仓库预发布](https://github.com/Kuko1414/CSCI5551_MemoryNavi/releases/tag/phase2-handoff-20261115)交付；使用有仓库权限的GitHub账号下载，也可在网页下载后放到 `results/handoff/`。无需真实数据即可联调的小型样例为 `tests/fixtures/spatial_memory_v2`：2 区域、2 对象、1 连接及 2 组合成图像，明确标记 `synthetic_fixture`，不能作为导航证据。开发查询可设置 `ROOM_MEMORY_SNAPSHOT` 指向该样例。

## 同帧图像和深度

当前 native bridge 新增 `/camera/frame_info`（`std_msgs/String` JSON，transient-local），保留 `/observe`、原始 RGB／深度和原有运动链。第一阶段独立压缩 topic／APF 没有因此自动接入 native launch。

`get_observation` 保存并返回相同的 JPEG85 字节：640×480，不缩放。每帧另存原始 RGB／float32 米制深度 `raw.npz`，以及同尺寸 16 位毫米 PNG（0 表示无效）。PNG 对整数值无损；毫米取整并不改变像素位置。投影优先使用原始浮点深度。

每组保存 `frame.json`：

- `image_id = img_<capture_session_uuid>_e<episode>_o<observation_id>`，重启不与旧数字编号冲突。
- 同一采集时间、640×480、内参 K、深度单位、机器人采集位姿与 `T_map_camera`。
- RGB／PNG／原始数组路径、SHA-256、采集来源和 world 哈希。

`ROOM_MEMORY_OBSERVATIONS_DIR` 可由操作者设置存储位置；默认由 `spatial_memory.frames.default_store()` 决定。ACTIVE.json 记录当前 session／episode。在线数字 observation_id 只在当前范围解析；旧 session／episode 的 image_id 投影返回 `stale_capture_scope`。显式离线 SDK 读取仍允许审查存档图。

```python
from spatial_memory import FrameStore, project_frame

store = FrameStore("results/observations")  # 换成运行时配置的实际目录
metadata, rgb, depth_m = store.load(image_id)
projection = project_frame(store, image_id, [400, 400, 600, 600])
```

bbox 始终是**原图 0–1000 坐标**。裁图返回 `parent_image_id`、`roi_pixels`、`T_parent_crop`，不能将裁图局部坐标直接当原图坐标。投影使用该帧的深度、K、采集变换，不能换成机器人移动后的当前 TF。保存变换沿用原生平地机器人 yaw 和实测高度模型，未声称新增完整六自由度相机标定。

PNG 独立解码（ROS 容器有 OpenCV）可写为：

```python
import cv2

depth_mm = cv2.imread("depth_mm.png", cv2.IMREAD_UNCHANGED)
valid = depth_mm != 0
depth_m = depth_mm.astype("float32") * 0.001
```

这是普通 16 位 PNG，不是带额外专用头的 ROS `compressedDepth`。

## 重采与重新发布

离线独占 Webots controller：`scripts/collect_spatial_memory.py`；只读复核：`scripts/audit_spatial_collection.py`；逐图审核后：`scripts/publish_spatial_memory.py`。导出器不保存或重写 world。采集允许复位机器人获取证据，属于数据建设，不计导航成功。原生 bridge、采集 controller、evaluation bridge 三者不能在同一个 Webots controller 接口同时运行。

本轮修复了同一个 ROS Header 被 odom 修改、导致观察 pose.frame_id 变成 odom 的问题；也修复了离线恢复场景时混用参数与实际物体变换的问题。早期失败和漂移审计保留在 results，最终补采后的对象最大位移为约 0.00000496 m。

开发模式 `RoomMemoryTools` 已能加载新快照，并优先使用快照区域 ID 和公共观察点。**它目前仍是全量开发查询，未实现研究三策略权限**；正式研究入口要等队友完成 A1–A6，详见 [对接说明](PHASE2_B345_HANDOFF.md)。

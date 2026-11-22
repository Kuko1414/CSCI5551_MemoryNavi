---
name: indoor-exploration
description: 使用授权房间记忆、当前 RGB 和 Nav2 完成找物、探索、巡检与返回，并用当前图像和真实停车汇报结果。
---

# 室内探索

读取任务、当前位置和最新一组图像。模型选择房间或对象，几何代码计算机器人能站的位置。通过原生 tool_calls 发出动作。

- 已知物体：在 room_memory 中按名称、别名、房间、属性和关系选出 object_id，直接调用 approach_target(object_id=...)。object_center_xy 表示物体占据的位置。机器人落脚点由工具计算。
- 视觉找物：在当前图中选中目标，使用 approach_target(image_id=...,bbox=[左,上,右,下])。框按原始图像的 0–1000 坐标。使用 pose_projection 检查对应表面距离和裁图。运动之后使用工具返回的新图重新确认。
- 探索房间：记忆中没有目标时，选择 public_geometry.waypoints 中的观察点，用 navigate_to(x,y) 跨房间前往。用 get_observation(front/left/right/doorway) 观察。门口左右观察会转动车身，读实际位姿与 heading_restored。需要最终确认时取停稳后的 front 图。
- query_room_memory 按 kind、room_id、record_id、query 筛选当前可见记录。room 查询给出对象 ID 和观察点。只有 selective 可以用 expand=true 扩展一间房。task_only 使用公共几何和当前 RGB 识别目标。多个子任务或重访按当前子目标重新选择记录。
- 遇阻：读取最新 pose、图像、导航状态。check_occupation 给出八个方向的车身可走距离。可以选择 navigate_to(direction=...,distance=...) 局部移动，或调用一次 recover_navigation，再依据新图决定下一步。已走过的观察位置可以用来返回。重复失败时换可行目标或主动报告 incomplete。
- 完成：看过最后一次运动后的确认图，识别正确目标，并按任务要求测量距离。调用 stop(enabled=False,finish=True,outcome="completed",image_id=确认图ID,report=实际结果)。未能完成时用 outcome="incomplete" 明确说明原因。最终报告引用实际图像和动作结果。

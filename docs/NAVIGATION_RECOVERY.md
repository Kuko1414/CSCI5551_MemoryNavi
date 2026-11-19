# 一次有限导航脱困

`recover_navigation(target_x=None, target_y=None)`是单个原生Agno工具。三策略共用相同schema、车身几何、Nav2动作和限制；由模型明确选择调用。它复用已有`stop / check_occupation / navigate_to / get_observation`，不自动重试或继续原目标。

## 输入与选择

通常调用`recover_navigation()`：复用本任务尚未完成的全局导航目标，以及最近导航失败记录。可显式传入一对已知地图坐标`target_x/target_y`，来源须为授权记忆或工具输出。目标导航成功后清掉原目标和失败记录，避免后续恢复继续偏向已完成目标。局部退出不清除尚未完成的全局目标。

先停车，取得实际pose和实时雷达。六个侧向候选为front_left、left、back_left、back_right、right、front_right；按现有矩形车身完整转向扫掠、直线可通距离和制动速度过滤。无目标时优先较大的可通距离；有目标时按本次可走距离＋朝目标的距离收益排序，其次可通距离、较小转角和稳定方向名。只依据扫描和目标几何，不读评分答案。

## 动作上限与收尾

1. 有可执行侧向方向时，直接选择一次侧向转向和短程前进。
2. 全部侧向转向都受阻且后方有空间时，最多先BackUp一次：≤0.30m、≤0.05m/s；重新取得扫描后再选择。
3. 最多一次Spin和一次DriveOnHeading，前进≤0.40m、请求速度0.15m/s，实际速度由已有制动估计裁剪。
4. 停车并取得新的front RGB；模型自行决定继续原目标、换路或结束。

上述距离是发送给Nav2的动作目标上限；实测位移单独记录，仍受原执行器的3cm终点容差和停车动态影响，不能把目标距离写成实测距离的严格上界。动作经现有原生Nav2执行，转向后用新扫描再次裁剪前进距离。普通navigate_to的默认行为不变。没有可转向方向但仍能直行时，不自动后退；后退只用于上述有限分支。取消／异常时取消注册工具进程并尝试最终停车、取图；任务入口另有独立cleanup停车。每次内部动作都经过当前TaskState，沿用预算、事件、运动分段和图片上下文。

## 返回值

| 字段 | 含义 |
|---|---|
| status=moved | 实测平移超过现有3cm容差；可能只有后退有效，不证明已脱困或目标完成 |
| status=blocked | 无可执行侧向退出，或没有有效平移 |
| status=failed | 动作、停车或取图失败；保留已发生的部分移动 |
| reason、steps | 具体分支及每个内部工具参数、结果或异常类型 |
| original_target、recent_failure | 调用开始时的任务内目标及最近导航失败 |
| actions | backup／spin／drive_on_heading的Nav2状态、请求值、实际起终pose、平移和转角 |
| selections | 初始及后退重测的实际pose、车身选项、候选排序和所选方向 |
| displacement_m | 起终点净平移距离 |
| actual_travel_m | 完成记录中的平移动作位移之和；动作异常导致记录不完整时为null，不估算路径 |
| parking、observation | 独立停车结果和结束后的新front观察元数据；JPEG由原生图片字段传递 |

Nav2状态4为成功，5为取消，6为中止。读取status时同时检查reason、actions、parking和observation。Spin后无法前进时保留真实转向；动作失败优先保持failed，即使已部分移动。原始图像和同帧RGB-D继续留档，新图进入[四图／四轮上下文](CONTEXT_WINDOW.md)，可以作为随后finish的确认帧；真实任务是否成功仍由独立评价决定。

skill见[导航说明](../agent/skills/indoor-exploration/SKILL.md)。没有新观察／可执行分支时不循环调用恢复；停车并如实finish incomplete。

## 已有验证与限制

离线回归与三个固定真实场景分别记录在本地 `results/navigation_recovery_20261118/`，不作为完整模型导航成功证据。前阻一次Spin＋Drive，实测净位移0.409655m；窄处先一次BackUp、再Spin＋Drive；无可行方向时返回blocked且动作数为0。三项均停车、零接触并取得新观察，前项结束后才启动下一项。目标动作上限与停车后的实测位移分别记录。

按用户要求，本轮新增的测试代码、障碍fixture、测试专用启动器、图片及原始运行工件仅保留本地，不随实现提交。完整任务导航和后续复测状态见[PROGRESS](../PROGRESS.md)。

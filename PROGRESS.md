# 项目进度

更新：2026-11-15（America/Chicago）。本表区分可运行原型、开发验证和正式研究结果。

## 2026-11-15 队友交付版本

用户要求重新分析交接前必要事项，无直接阻碍即可提交。本轮按最新范围只复核代码入口、依赖及数据可取得性。安装缺陷已修复；从暂存源码导出独立目录、安装真实图像包后，宿主RoomMemoryTools成功查询8区域／194对象，快照0ccffe17f2f1a08721e3。没有因全部门口、全目录审核或历史运动诊断延迟队友接入。证据在results/handoff/phase2_20261115/clean_checkout.json。

交付使用`work/phase2-memory`协作分支和面向main的草稿PR；源码只包含当前快照JSON、小型合成fixture、代码及文档，较早未发布快照移到results保留。240组真实RGB-D通过[私有仓库预发布附件](https://github.com/Kuko1414/CSCI5551_MemoryNavi/releases/tag/phase2-handoff-20261115)提供，下载／安装命令已补入[数据说明](docs/SPATIAL_MEMORY_V2.md)。主入口见[队友交接](docs/PHASE2_B345_HANDOFF.md)。不把图像包塞进Git源码历史，不合并main。

本方后续继续定位完整位姿执行失败并支持实际任务联调；队友可直接开始三策略、图像历史、终态和事件接口。模型实验仍为0次，本轮无新增模型调用／仿真运动；已有验证结论和失败记录保留。最终提交、PR及附件状态以GitHub和本轮交付记录为准。

## 2026-11-15 按用户要求收敛到项目主线

用户明确不需要过度校验和安全性代码，忽略不影响项目进度的bug。已同步PROJECT_INTENT、AGENTS和IMPLEMENTATION_SCOPE：不再扩展通用防御／边界检查，不把全目录视觉审核、全部门口实走或无关bug清零作为交付门槛。当前推进数据与图像可用、队友agent接入、实际导航和研究实验；已有运动停止及实验数据对应关系继续保留。

对确实影响队友使用的数据补装问题仅做最小修复：版本目录已存在时，从数据包补齐内容。用当前真实240组RGB-D包模拟“已有Git JSON、尚无图像”的目录安装，完整快照加载通过；既有交接测试3项通过。证据：results/b345/20261115/final/data_install_fix.json、data_install_tests.log。下节安装缺陷的“未修复”是此次修改前的历史状态。

已对照新旧执行接口和历史Nav2日志；完整位姿运动失败原因仍未确定，没有凭推测改控制器或放宽成功标准。本轮未重启仿真／调用模型，也未新增安全层。后续交接与队友接入可以继续，实际影响导航的执行问题保留为本方主线待办。

## 2026-11-15 队友交付前复核：发现快照补装缺陷

用户询问是否可交接及本方剩余任务。复核确认代码仍未提交／推送，真实图像包尚未分发；队友可以按现有契约开始开发，但完整交付前还需修复安装路径。用合成fixture模拟新Git checkout（目标版本已有被跟踪的JSON，图像文件尚未安装），`scripts/spatial_memory.py install` 在检查已有目标目录时抛出FileNotFoundError，未从已校验的归档补齐图像。本轮只定位并复现，尚未修复。此前“安装／重载通过”对应空目标目录及完整快照，不覆盖这种新克隆补装场景。

本方后续优先级：修复上述安装缺陷并做干净checkout验收；提交／推送功能分支并分发校验图像包；对照原生导航工具排查新完整位姿执行的短距离失败；完成任务目标最终视野和未通过连接的资格核验。队友继续负责策略／受限上下文、工具包装、finish与事件接口，执行器问题仍由本方负责排查。当前研究实验次数保持0。

## 2026-11-15 B1/B2 数据与图像、B3–B5 研究底层已实现

用户已要求实施 B1/B2，并继续 B3–B5；能完成的底层先做，AI skill／tool 的不足交队友补充。实现位于 `work/phase2-memory`，基线 main 为 b371408（整合 34cedf3）。这次尚未合入或推送 main。详细实现见[空间记忆 v2](docs/SPATIAL_MEMORY_V2.md)、[队友对接](docs/PHASE2_B345_HANDOFF.md)，数据和失败证据见[验证记录](docs/PHASE2_B345_VALIDATION.md)。下文“第二阶段待实施”是此前历史状态，以本节为当前进度。

**B1/B2。** 新增宿主／ROS 共用的 spatial_memory SDK、JSON Schema、原子快照发布／校验安装和小型合成 fixture；当前真实快照 0ccffe17f2f1a08721e3 含 8 区域、194 语义对象、7 连接候选、24 公共几何点、240 组 RGB-D，37 对象及 8 区域有助手逐图确证。区域沿用地板分组，16 个对象缺碰撞体；连接均未实走认证，不宣称全部对象视觉完备。完整图像包留在 results/handoff，JSON／小型 fixture 可进 Git，数据包尚未上传或同步共享盘。

native bridge 新增同帧 /camera/frame_info、会话 UUID 与唯一 image_id，get_observation 返回规范 JPEG85 字节，保存 640×480 RGB／原始浮点深度／毫米 PNG／采集变换。投影使用原始深度及拍摄位姿，旧 episode／session 拒绝在线复用；数字 observation_id 仍支持当前范围。修复 ROS Header 共用导致的 map／odom 错配，及采集过程中恢复物体变换的问题。当前开发 RoomMemoryTools 能读取 v2，但研究三策略查询权限尚未实现。

**B3。** 共用几何函数从对象 AABB 或同帧图像深度点生成完整 [x,y,yaw]，检查原生矩形轮廓、代价图与 Nav2 规划；目标朝向完整交给原生执行器，不新增另一套速度控制。14 个任务全部找到规划候选，7 门口中 3 个规划路径穿过指定连接。实际 T01 跨房间诊断虽进入厨房但超时；两次短位姿诊断也未在期限内完成，均停止并保留失败，不能计成导航成功。

**B4/B5。** 已提供 4 pilot＋10 comparison、独立答案、72 槽位计划矩阵、单模型 12 项预算计算器；14 个起点真实复位／静止取图均零接触，初图经过助手核对，最终目标视野和全路径仍未资格冻结。新增独占 evaluation bridge、隐藏真值、进程级看门狗、在线／运动计时、请求／usage 记录、整机内存采样、独立评分与日志重评分。agent.runner 研究能力预检尚未通过；不会把旧 Agno 文本返回或 finally 停车补成成功。

**验证。** 宿主锁文件环境 69 passed／7 skipped，ROS 74 passed／4 skipped；三包 clean build 通过。新进程安装／重载真实包一致，旧帧拒绝已实测。最后 14 帧的 RGB／depth 均为 640×480，规范 JPEG 字节一致，深度最大取整误差约 0.5 mm。world／地图／基础 Nav2 与生成器 5 项哈希未变；最终补采物体最大漂移约 4.9564e-6 m。早期依赖缺失、构建错误、候选规划及运动失败均留在原始日志。

本轮无模型生成，pilot 0/12、对照 0/60。MCP、旧 APF／压缩 topic 未混入 native launch，模型服务配置未改。队友下一步补 A1–A6：策略权限／实际上下文、4 图历史、finish 确认帧、事件与取消，以及几何工具和恢复 skill；完整位姿执行仍需联调。B6 的双人盲审、正式实验和结果分析待实施，80% 仍非开发开工门槛。

收尾：终态严格布尔检查后补跑运行器／看门狗10项通过；14份文档122个本地链接有效，diff／Python编译／shell语法检查通过。机器人已确认零速，隔离容器csci5551-b1b2与本轮拥有的Webots进程已停止；主项目容器保持原先停止状态，Qwen与LAN网关继续running。原始proposal、ENGINEERING_PLAN、活动world和Nav2基线未改。

## 2026-11-14 main整合队友已测代码与研究计划

用户明确要求把本轮资料及已测队友代码整合到main并推送。先提交复测报告、固定任务及第二阶段计划（5898abf），再合并work/current-state-20261109的34cedf3；两条独立历史的34个重叠文件逐项解决，保留双方Git历史。当前研究入口采用队友agent、原生sim_bridge／ros_client、native Nav2及已测公寓／地图；模型32图配置、Spark systemd、LAN网关、研究文档、测试和既有基础模块沿用main。

原APF／RelativeGoal／压缩传感器源码及测试保留，但不混入当前native launch。官方原文件仍保留，旧main附件另存complete_apartment_official.wbt及对应scene；研究world保持34cedf3的9540ee…哈希，门／屋顶差异明确记录。队友原进度／说明另存docs/history/teammate_34cedf3，作为历史材料而非当前指令。后续研究分支从整合后的main派生，公寓语义数据和72次研究实验仍未实施。

合并补齐Spark入口：project.py支持默认公寓和robot-only，显式生成并加载native Nav2参数；bootstrap保留已测world／地图，不自动重新生成。普通bind mount会暴露宿主agent/tools/room_memory.py，新增run_ros_tool.py先加载ROS包再运行工具，解决同名遮蔽；仅调整transport调用入口，没有改队友导航／投影算法。README保持英文主版，另有中文说明，结构与运行契约同步当前代码。

本轮验证：宿主44项通过，1组OpenCV测试因宿主依赖缺失跳过；Humble侧30项通过、3项宿主Agno测试跳过，OpenCV组在容器通过；三个ROS包构建通过。完整源码挂载下的真实Python工具进程用合成RGB-D输入验证投影2.12m和两张返回图，属于接口／导入smoke，不是模型导航成绩。CLI帮助、shell语法、source launch参数及原生配置检查通过。无模型生成、无机器人运动，既有导航复测结果保持原样，已知图片上限／回正问题不改写成已解决。

提交只包含源码、公开配置、文档、测试与任务定义；.env、凭据、模型权重、构建缓存和原始运行证据不进入Git。本轮整合检查工件在results/integration/20261114_main；最终提交与远端状态以Git记录为准。

## 2026-11-14 第二阶段研究计划已整理（待实施）

依据2026-11-13用户最新指示，推进proposal的房间记忆研究，不再以单项全通过或80%成功率作为开工门槛。三项已确认选择：单模型三策略；沿用队友34cedf3已测执行链、MCP后置；12次pilot＋60次对照。最后的可见性评分提问被中断、未收到选择，明确采用自动几何／停车／接触＋人工盲审作为规划默认，未记成用户确认。

已阅读原始proposal、现有范围／运行契约、工程审查、两边记忆实现和最新真实复测，形成[研究总计划](docs/plans/PHASE2_RESEARCH_PLAN.md)、[队友AI计划](docs/plans/PHASE2_AI_PLAN.md)、[本方数据／评估计划](docs/plans/PHASE2_DATA_EVAL_PLAN.md)。计划包含离线理想公寓快照、无语义公共几何、三策略实际入模／查询权限、图像历史最多4张、机器可读终态、单模型预算与配对矩阵、独立盲审和成本分析。80%保持研究目标，阶段完成按数据与分析是否完整可信判断。

本方负责公寓数据、几何接近点和独立评估；队友负责原生agent的策略／检索／上下文／终态，两线可由小型fixture并行启动。已明确研究world与main原样官方附件的差异，不混用执行器或旧评分成绩。两个模型／两个布局120次完整研究、MCP迁移与自动实例分割后置。

只读确认本地vLLM协议支持cache_salt、Agno支持extra_body，以及模型generation_config的采样默认值；仅作为实现依据，未执行缓存隔离或新profile的模型验证。8192输出上限等新增值均标为工程默认，须在pilot前共同冻结。原始proposal和ENGINEERING_PLAN未修改；本轮未创建实施分支、修改业务代码、启动仿真、请求模型生成或执行72次实验。

交付验证通过：9份文档的87个本地链接有效，代码块闭合，12＋60＝72的矩阵算术、用户确认／默认值区分和待实施状态一致，git diff --check通过。原ENGINEERING_PLAN、英文README及队友源码未改；原始proposal保留并记录哈希。[检查记录](results/planning/phase2_20261114/validation.json)。本轮仅交付计划，第二阶段实际运行数为0。

## 2026-11-14 共享盘重新挂载（已恢复）

用户要求恢复 `/mnt/glinet`。初查旧共享地址为 `//192.168.8.1/disk1_part1`，SMB 445／139 端口可连通，但挂载不存在。`sudo -n mount` 因需要密码退出；用户随后在本机终端执行挂载并完成认证。

复核证据：`findmnt --mountpoint /mnt/glinet` 确认上述来源以 CIFS 挂载，容量约14.4 TiB、已用1.6 TiB、可用12.9 TiB；原 `spark/Project/CSCI5551/` 目录可列出源码目录、README及两个ZIP。实际读取README与两个ZIP的开头成功，ZIP签名正确；这不是全盘完整性检查，也未执行写入测试。

本轮未读取或记录密码、打开凭据内容、修改共享盘文件、同步交接材料或重启模型／ROS服务。尚未配置开机自动挂载，重启后可能需要再次挂载；此前交接材料版本更新仍是独立待办，不能把挂载恢复当作同步已完成。

## 2026-11-12 队友修复版独立复测（已完成，冻结类别3/5）

按用户要求fetch队友work/current-state-20261109，最新34cedf3；另建隔离工作树及csci5551-agent-review-fixed容器，未合并main。沿用上轮5个导航prompt／起点、40次请求／1200秒总时间／720秒模型时间，新会话逐项复位；补跑原地只读和doorway左右回正。新版原生factory预加载skill，启用新stop(finish=True)结束机制、同帧RGB-D投影、转向后新静止观察和仿真时间动作等待；没有为测试补写队友生产逻辑。稳定性回正须两侧请求实际完成，不能只凭最终朝向接近判通过。

三个ROS包构建通过，新锁文件独立venv同步及main --help通过，无Windows常量补丁。world／地图与上轮哈希一致；实际节点已确认Smac、雷达局部图、20Hz行为循环、Spin最低0.04／最高0.4rad/s及新制动参数取值，Nav2 active。源代码和10个ROS工具副本哈希一致。冻结协议见evaluation/agent_qualification_20261112_fixed.json，原始证据在results/agent_qualification/20261112_fixed/。

五项导航全部执行，按原冻结类别3/5通过：冰箱16次请求、独立距离0.609m；room_1床15次、0.313m；room_2床13次、0.586m。三项均有同帧原图／裁图、独立目标几何、主动finish-stop及零接触核验；工具表面距离另记，不混为边界距离。电视第34次请求携带34张图，超过服务32张上限，原生RunError退出，距电视5.592m；最后测距框落在墙边，非电视。不是40步耗尽，也未中途改模型限制帮助通过。

沙发15次后测量黑色扶手椅表面0.313m并停车，冻结Sofa实例距1.174m，因此保留原类别下未通过。原中文“一张沙发”未区分单人扶手椅，是评测prompt歧义；不能简单归咎于模型误识别或测距计算错误，不事后把宽口径成功替换进主分母。具体类别、原图、当前深度及旧相同world参考几何已单列审查。

稳定性单列：S1保持静止且完成相机／雷达／记忆读取，但未调用stop却称已停车，未完整通过；S2两侧转向完成，实际finish-stop有效，但回正0.061809rad（3.54°）超过0.05rad，heading_restored=false却报告已恢复，未通过。全部7项零接触；本轮仍有5次仿真时间120秒全局超时、1次status4但arrived=false，不能说所有动作均已修好。未触及40次／1200秒／720秒总预算。详见[修复版复测报告](docs/AGENT_RETEST_2026-11-12.md)。

相较上轮冻结类别1/5，本轮有更多明确成功样本，但小样本不证明总体成功率；图片历史、完成判定、回正和任务歧义尚未闭合，不进入正式pilot。结束后确认停稳并关闭隔离栈；主ROS仍保持开始时的停止状态，Qwen未重启且active；源码／skill／工具／world哈希未变、分支tracked diff为空。新增报告及任务集保留本地，未合并／推送队友分支。

## 2026-11-11 40次模型请求预算复测（已完成，1/5通过）

用户要求检查提高到40步后能否完成。同一7f54cf9分支、原prompt／skill／tools和5个导航任务／起点，每项新会话运行一次；请求上限20→40，同时总墙钟600→1200秒、累计模型时间360→720秒，以免新增步数被旧时间上限截断。模型thinking和输出配置不改。这是扩大三项预算的开发复测，不是只改变请求数的严格对照，也不沿用旧20轮的通过率声明。冻结任务见evaluation/agent_qualification_20261111_budget40.json，原始证据单独保存在results/agent_qualification/20261111_budget40/；此前全部样本保留。

5项均已执行，开发验收1/5通过：room_1床在第20次请求停车、第21次请求完成报告，最后模型图像可见正确床，采集时距目标0.284m，停稳且零接触。采用实际RGB人工独立核验，未声称完成正式实例分割像素评分。冰箱35次后自行结束、距目标3.325m且缺最终停车；电视24次后错误报告完成、实际4.651m；room_2床40次耗尽、距目标2.184m；沙发第6次请求发生一次物理接触后中止、距目标2.601m。前4项零接触。全部运行低于原600秒／360秒时间上限；本轮新增时间上限未触发。

本批次记录6次全局120秒等待超时、11次原生status4但arrived=false。沙发接触发生在left 0.4m局部动作的Spin后直行阶段，具体碰撞物体未记录；它在第6次请求发生，不能归因于额外20步。N5初筛漏算尚在执行的移动而误标最终stop，最终审计已纠正，保留原score且失败结论不变。五次新会话不能证明总体成功率提高；40次能容纳收尾，但尚不能通过可靠性准入，不进入正式pilot或研究功能扩展。详见[40步复测报告](docs/AGENT_BUDGET40_2026-11-11.md)。

开始时主ROS容器及其记录的Webots已停止，仅启动隔离csci5551-agent-review-40／域56／端口1236。结束后确认停稳并关闭隔离栈，主环境保持原停止状态，Qwen服务未重启且仍active。源代码／skill／工具／world哈希前后一致，分支tracked diff为空；没有修改队友生产代码。协议、任务副本、文档链接和最终评分一致性检查见本轮证据目录。

## 2026-11-09 启动的队友 agent 独立验收（已完成，未达标）

按用户要求评估分支work/current-state-20261109，固定7f54cf9。使用隔离工作树、ROS域56、Webots端口1236及原分支world/native Nav2；模型为本机白名单qwen3.6-35b-a3b，区别于队友Windows/OpenRouter组合。原样Linux工具因CREATE_NO_WINDOW缺失失败，诊断入口将该标志置0并适配ROS安装路径，分支源码及工具副本保持不变，未合并main。

预先固定5任务×4次、16/20门槛；出现5次明确失败即按规则终止。主统计0/5成功，15条未执行，不计成失败。冰箱、电视、room_1床、room_2床、客厅Sofa的最后距离分别为3.340、4.045、0.625、2.013、2.344m；前三项耗尽20次请求，room_1最后相机背离床且没有完成终止，room_2如实报告被困，Sofa任务报告完成但不满足预定类别/距离标准。只读稳定性通过，左右观察回正误差0.108rad而未通过。主批次和稳定性记录均零接触，不等于任务成功。

N4首轮的验收器未及时计入在途流式请求，实际至600秒总时限结束；该样本保留并单列，主表使用修正计时器后相同prompt/起点、新会话的复测。单列冰箱重复性诊断仍耗尽20次请求，距目标1.109m。没有删除失败、把未跑任务计失败或把诊断结果混入主统计。

已定位：转向后未等待新静止观察；主批次11次原生status4但工具3cm条件不满足；5次全局120秒等待超时；目标深度接地缺失、只凭视觉大小判断完成；本地thinking/输出设置未固定。三组短步对照原样1/3达到3cm，诊断中仅增加新静止观察后3/3，未修改生产分支。长思考的同一输入关闭thinking/限制512输出后5.98秒返回stop，仅为API诊断，不计任务成功。Sofa/Armchair类别歧义与机器人原点距离口径单独记录。

当前只有8个几何区域，语义对象和连接为0，三策略未接入Agno；工具走Docker exec而非约定MCP，APF/接口也与main不同。因此暂不推进正式pilot/主实验，先按[验收报告](docs/AGENT_QUALIFICATION_2026-11-09.md)的修复优先级处理。任务定义见evaluation/agent_qualification_20261109.json，原始证据与汇总在results/agent_qualification/20261109/。

隔离测试容器/测试Webots已停止。主分支起初/observe不可用，原记录Webots进程已退出；结束后已重新启动官方公寓，域55的APF为idle，机器人在[-8.5,-4.5]待命，cmd_vel只有apf_controller发布。Qwen服务未重启；源分支保持原样。

恢复启动自动重导出的地图差异已归档，Git原地图已恢复并重新加载；本轮工作区仅有报告、固定任务集和进度更新。协议哈希、JSON、文档链接与diff检查通过。

## 2026-11-09 README 英文化

按用户要求将根目录README完整改为英文，并在AGENTS记录后续保持英文的偏好。保留官方公寓默认场景、启动命令、接口与历史实验边界；同时纠正README中set_motion_enabled仍归属sim_bridge的过时说明，以及空闲cmd_vel发布描述。仅改文档，未修改代码或运行服务；交付检查为README语言、链接、命令保留与diff格式，不重跑仿真。

检查通过：README无中文字符，17个链接无本地缺失目标，原有命令行均保留（中文输出目录占位符改为英文示例），Markdown代码块与diff格式正常。

## 2026-11-08 Git 交付与等待下一步

用户要求将当前工作提交到GitHub后等待下一步。本次归档包含压缩RGB-D／相对运动／停止与APF、官方complete_apartment原文件及运行地图、接口与协作说明，以及同工作区已完成并记录的Qwen单请求32图配置。原始运行证据仍留在results，凭据、权重、缓存和私有配置不进入Git。

验证沿用本轮已完成的本地40项、Humble29项、Layout A底层9/9和官方公寓基础3/3结果；提交前检查diff格式及文件范围。本次交付后不继续扩展功能或启动新实验，等待用户下一步指示。

## 2026-11-08 官方 complete_apartment 已接入并作为默认场景

用户明确选择官方完整公寓，替代简化地图作为当前运行场景。保留官方R2025a原文件 `assets/worlds/upstream/complete_apartment.wbt`，SHA-256为e1d2abd9a73e30bd718499a706781178b6e227efc17851abd88e4022b1d5578a。运行world只解析固定R2025a资源URL、增加当前机器人与轮胎接触参数/random seed；官方环境从Viewpoint到末尾逐字保留，家具、房间及门洞均未简化，门保持官方默认状态。

当前已加载complete_apartment，机器人复位到[-8.5,-4.5,0]待命。make robot-up、project.py和launch默认值均已改为官方图；bootstrap准备官方world。保留8个官方地板区域，从Webots展开的真实碰撞几何导出780个轮廓，未出现不支持的碰撞类型。Nav2使用276×285、0.05m占据图，实际map的40882个空闲栅格与导出文件一致。原16ms物理步长保留，RGB-D仍160ms、scan仍96ms采样。

官方图实测 **3/3通过、零接触**：640×480压缩RGB-D及同帧元数据（最大深度误差约0.50mm）、0.4m相对前进与±60°转向、真实家具附近的APF和主动急停。APF从0.253m净空退到0.422m后释放，主动急停漂移约1.35e-8m；未注入额外测试障碍。证据在 `results/complete_apartment/qualification_v1/`：report.json、events.jsonl、summary.json、readback.json、rgb.jpg和运行日志。来源与官方环境保真测试已加入，本地40项通过（1组cv2测试转容器）、Humble29项通过，三个ROS包构建通过。

初次几何遍历使用了内部PROTO不支持的getId调用，产生错误且漏计内部碰撞体；修正为按展开字段递归组合变换后完整导出780个轮廓，无该错误。首次日志保留在 `results/complete_apartment/initial/map_export.log`。启动顺序确保新导出完成后Nav2才加载地图。

本轮只完成官方地图的ROS底层接入与基础实测；官方图的语义记忆、对象评分任务、跨门路线和正式矩阵仍需后续适配。旧layout_a/layout_b及其成绩作为历史回归保留，不迁移成官方图成绩；官方门默认关闭，且0.90m左右门洞与当前轮廓外0.30m净空策略的兼容性需在跨门阶段另行处理，未擅自加宽门洞或降低已确认阈值。

## 2026-11-08 Qwen 多图请求上限调整

用户要求一个任务能够使用多张图片。已将 configs/qwen36_spark.json 的 `--limit-mm-per-prompt` 中 image.count 从 1 调整为 32，覆盖一次请求完整 messages 中的当前与历史图片。32 为工程起始上限，不是任务累计拍摄上限或正式实验预算；每图 max_pixels=1048576、256K 上下文、单请求及 4 GiB FP8 KV 保持原配置。同步更新模型部署与组员 API 说明，图片历史策略仍由组员 agent 实施。

已停止 systemd 单元、按新参数重建本项目容器，并恢复 systemd 管理；实际容器参数与配置哈希一致，active/running、NRestarts=0、OOMKilled=false，启动期间主机最低可用内存 71.79 GiB。真实 API 验证通过：双图电视/植物识别、同任务两轮历史图片、单消息 32 张不同的 640×480 保存帧、多轮消息合计 32 张、33 张按预期返回 400，以及组员凭据经本机 LAN 网关的 32 张请求。LAN 验证从 Spark 自身发出，路由确认走 lo，不等于组员设备入站验证。

证据在 `results/model_validation/multi_image_20261108/summary.json`、`service_state.json` 及各原始响应。首次宽泛双图提示正确识别对象但返回 main_object 而非要求的 categories，作为格式失败保存在 attempt_01/；明确 JSON 模板后通过。现有四项文字/思考/单图/原生工具调用验收也全部通过，见 `results/model_validation/20261108T062113Z/summary.json`。本轮为服务容量及保存图片验收，没有执行实时导航、正式实验或重新验证近 256K 容量。配置 JSON、相关文档链接与 diff 格式检查通过。

## 2026-11-08 ROS 底层实施与实际验收

已按用户新版边界完成 Python 节点、topic 与控制底层：rgbd_transport 发布同帧640×480 JPEG／毫米16位PNG及拍摄CameraInfo／pose／TF；relative_motion_controller 接收 RelativeGoal 并报告停稳后的结果；apf_controller 唯一发布最终cmd_vel，提供普通停止、主动急停、显式解除及全周APF。参数集中在 configs/robot_runtime.yaml。旧五个 /agent/* 服务方案未实施，现已替换为 [共同接口 v2](docs/plans/INTERFACE_CONTRACT.md)。start_task、prompt／skill／tools和AI工具循环由队友负责。

三个ROS包构建通过；本地38项测试通过、1组OpenCV测试因宿主venv无cv2而跳过，该组已在Humble执行，容器共27项通过。最终真实Layout A验收 **9/9通过、全程零接触**：压缩传感器、前进／60°转向／组合目标、前方突现障碍、前后夹障、侧墙、墙角、有出口的窄通道、退避中主动急停、雷达中断。相对运动三目标最大位置误差0.1176m、航向误差0.0868rad，均在现有Nav2阈值内；压缩深度最大误差约0.50mm。测试统计中的相对运动合为一个验收项。

证据：`results/infrastructure/20261108_live_v3/report.json`、`events.jsonl`、`summary.json`（含源码／配置指纹）及图像、nav/sim/Webots日志。独立测试控制器插入真实可碰撞Solid并暂停真实scan发布，不用合成LaserScan冒充实测。结束后已清除夹具，重启课程ROS并复用Webots，正常模式再次取图通过；`/test/*` 不进入正常sim_bridge。该轮验收结束时为Layout A底层运行；之后已切换官方公寓，见本页最新条目。

保留初次失败与修正：启动时Flatpak仅有旧580.173.02图形库，安装匹配宿主580.178.04的用户级扩展后恢复；相对节点最初误用rclpy保留handle属性，已改名；Nav2完成后增加停稳阶段；v2的雷达中断暴露底盘订阅队列积压旧速度，最终cmd_vel收发深度改为1，v3通过。v2窄通道仍有可通行出口，调整测试为实际退到出口或无解时blocked，v3实际退离后释放。v2原始失败记录完整保留。

本轮底层工作未操作Qwen服务；同工作区并行完成的多图模型配置记录保留在上节。新APF链路的模型导航、组员设备MCP联调、Layout B新底层复测及正式研究矩阵仍待后续完成，不能用本轮9项基础设施测试替代。

交付检查：修改文档中的113个本地链接全部有效，Python源码编译与git diff格式检查通过；正常模式状态读回保存在 `results/infrastructure/20261108_normal_start/state.json`。接口与分工已同步到README、structure、运行契约和两份计划，原proposal未改写。

## 2026-11-07 GitHub 源码基线准备

用户要求将项目源码和文档提交到新 GitHub 仓库，再拆分组员的 MCP／AI 工具计划与本方的 ROS 2／仿真计划。当前整理 Qwen3.6 部署、两人模型 API、客户端、已有接口说明及原型源码为共享基线；原 proposal 和已有审查材料保留。补充忽略任意层级的 credentials/ 与 tokens.json；.env、.runtime、results 原始工件、模型权重、venv 与 ROS 构建产物继续排除。

验证：候选 204 个文件约 1.5 MB，无大于 5 MiB 的文件；公开配置中的 key 为占位符，凭据模式检查未发现匹配。`make test-local` 本轮 28 项通过。GitHub CLI 原登录失效，已发起 Kuko1414 设备授权；此时仅准备本地提交，远程创建与推送状态将在完成后更新。尚未实施 MCP 或新增 ROS 接口。

后续完成：用户完成设备授权后，已创建私有仓库 [Kuko1414/CSCI5551_MemoryNavi](https://github.com/Kuko1414/CSCI5551_MemoryNavi)，main 已推送原型历史及源码基线 `4f0b808`；origin 已配置。未上传凭据、权重、构建缓存或原始结果。

## 2026-11-07 两人基础设施计划交付

用户确认原生 Qwen tool_calls、MCP 导航主链路和组员电脑运行完整 agent 后，要求按团队职责拆分。已编写 [Plan A：组员 MCP／AI](docs/plans/MCP_AI_PLAN.md)、[Plan B：本方 ROS／仿真](docs/plans/ROS2_SIM_PLAN.md)，以及双方共用的 [接口契约 v1](docs/plans/INTERFACE_CONTRACT.md)。统一五个 `/agent/*` 服务的 ROS 类型与字段、十个项目 MCP 工具、六个模型工具、观察／操作 ID、终态、计时和端口；分别列出 A-01～A-08、B-01～B-09 的完成标准及联合六次 smoke。

已有源码与新计划明确区分：当前仍为直接 ROS 原型，未创建新 srv／agent_executor／MCP 服务，未进行本轮仿真、导航或组员远程控制。基础设施实施是下一步；正式两模型 pilot 和主实验继续待办。本轮计划仅修改文档及提交忽略规则，未更改模型、仿真或业务运行逻辑。

验证：本轮涉及的 11 份 Markdown 共 90 个本地链接检查通过，五个服务名／类型与 srv 草案、六个模型工具、A 的 8 项与 B 的 9 项验收编号一致；`git diff --check` 通过。`.env`、credentials、tokens.json、venv、ROS 构建目录和原始结果的忽略规则生效；源码基线的 28 项现有测试已在本轮运行通过。

## 当前状态

基础闭环此前已实现并实测。2026-11-07 驱动修复并重启后，内核 7.0.0-1025-nvidia 已加载 NVIDIA 580.178.04，Qwen systemd 服务 active/running；本机四项模型验收及 192.168.8.140:8012 LAN API 均已复测通过。组员通过 GL.iNet 的 Tailscale 子网路由访问该地址；本轮未从组员电脑测试入站连接。课程 ROS 当前使用官方complete_apartment底层运行，机器人在初始位置待命，Flash 保持关闭。共享盘 /mnt/glinet 仍未挂载，交接目录更新待同步。

两张地图共 10 个固定目标通过几何导航、实例可见性、距离、静止和零接触检查。三种记忆策略都有 Flash-Next 的实际物理闭环运行，Task-only 图像框接地已成功；35B 已完成 API 图文验收。双模型完整 pilot、预算冻结及 120 次主实验尚未执行。两人 Tailscale API 已部署，工作区 venv 与组员客户端已就绪。

## 任务表

| ID | 任务 | 状态 | 证据/剩余工作 |
|---|---|---|---|
| D01 | 固化项目思想和用户约束 | 完成 | PROJECT_INTENT.md、AGENTS.md |
| D02 | 三款模型白名单 | 已实现运行时基本校验 | configs/model_allowlist.json；正式权重 manifest 仍待完成 |
| D03 | 工作区结构与运行入口 | 完成 | structure.md、README.md、Makefile、scripts/ |
| R01 | ARS 五席位审查 | 完成：Major Revision | docs/reviews/；保留原始材料 |
| R02 | 落实影响闭环和实验的修订 | 核心接口已落地 | docs/IMPLEMENTATION_SCOPE.md、RUNTIME_CONTRACT.md；不影响运行的报告细节暂缓 |
| E01 | 独立 Humble / Nav2 容器 | 完成；当前底层运行 | csci5551-room-memory；configs/environment_inventory.json |
| E02 | 两图、传感器、TF、导航、复位与停止 | 完成基础验收 | A v6 5/5、B v5 5/5；实际取消和迟到命令测试通过 |
| E03 | 原子记忆、三策略、检索、bbox 接地与任务 action | 完成原型 | 10 项纯测试；真实模型闭环通过 |
| E04 | 白名单模型正式部署与 pilot | 部分完成 | NVIDIA 35B NVFP4 已部署，256K/单请求/4 GiB KV，真实图文、工具调用及 261888-token 输入通过；3.8-27B 权重缺失；完整 pilot 未执行，formal_ready=false |
| E05 | 正式矩阵和预算 | 算法/计划已生成，未执行 | results/planned_matrix.json 为 120 行计划；没有正式结果 |
| E06 | 规则对照、云端参考、干扰物/移动目标、最终报告 | 延后 | 不作依赖这些未执行工作的结论 |
| E07 | 两人路由 API、venv 与远程适配器 | LAN API 已恢复并复测 | 每人独立 key，192.168.8.140:8012；两份凭据文字生成、组员图像/SSE 通过；组员端入站连接待对方确认 |
| E08 | GitHub 协作基线与两份基础设施计划 | 已更新为底层接口v2 | docs/plans/；组员负责AI工具，本方提供Python节点和topic |
| E09 | 压缩RGB-D、相对controller、停止与APF | 已实现；Layout A实际9/9通过 | results/infrastructure/20261108_live_v3；历史底层回归 |
| E10 | 官方complete_apartment接入 | 已作为默认；基础实测3/3通过 | results/complete_apartment/qualification_v1；官方记忆与跨门实验待适配 |

## 验证入口

完整索引见 [docs/VALIDATION.md](docs/VALIDATION.md)。

- `results/qualification/v6_layout_a.json`：5/5；`v5_layout_b.json`：5/5。
- `results/evaluation/smoke_a_task_only_plant_v4/report.json`：无记忆搜索和当前图像接地成功，12 次模型调用。
- `results/evaluation/smoke_a_complete_plant_v2/report.json` 与 `smoke_a_selective_plant_v2/report.json`：完整/选择性记忆真实闭环成功，均为 2 次调用。
- `results/evaluation/smoke_b_selective_plant_v2/report.json`、`smoke_b_selective_tv_v1/report.json`：第二地图植物与电视 pilot 成功。
- `results/safety/stop_and_late_command.json`：机器人实际运动后取消，迟到速度命令未使它恢复运动。
- `results/development_summary.csv`：保留全部开发尝试，包括失败和取消，不计算正式研究成功率。
- `make test-local`：当前 28 项通过（15 项项目逻辑＋13 项客户端回归）；`make test` 在 Humble 容器中复核其中 15 项通过。原三个 ROS 包构建和 Python 3.10 编译检查通过。

不同开发版本的 smoke 不合并成正式配对成本比较。早期路径累计、转向摩擦、单束激光异常、bbox 格式、图形资源、长方形接近点和切图命令 flush 问题已记录并修复；原始失败证据未删除。

## 环境管理事实

- 机器人容器 Ubuntu 22.04 / ROS 2 Humble；宿主 Ubuntu 24.04 / aarch64 / GB10。
- ROS 域 55，Webots 控制器端口 1235；模型本机 API 127.0.0.1:8011，小组 API 192.168.8.140:8012（经 GL.iNet 子网路由）。旧 Flash 18300 入口已关闭。
- 模型暂停后的原容器遇到陈旧 NVIDIA CDI 路径，已保留文件系统和原配置，通过显式 nvidia runtime 恢复。API 与实际推理均验证成功；旧容器保留为 qwen38-flash-cdi-backup-20261106。
- 恢复细节和资源限制见 docs/OPERATIONS.md；完整私有备份在 .runtime/，不进入 Git。
- 切图使用 `python3 scripts/project.py switch --layout ...`，避免重复创建 OpenGL 上下文。停止本项目用 `make stop`，不会停止原模型或原 MemoryNavi 容器。

## 已有授权与下一阶段

用户已明确授权执行，并要求不影响闭环和实验的报告细节不阻塞实现。模型仍只允许 Qwen3.6-35B-A3B、Qwen3.8-27B、Qwen3.8-Flash-Next。新要求已授权部署 Spark 优化的 35B：256K、单 agent、适量 KV，优先速度与能力；Flash 的停止意图仍有效，不改动其他无关服务。

下一阶段由队友接入官方公寓的ROS底层，完成MCP／AI工具与组员远程闭环；适配官方地图语义数据、评分任务及跨门执行后，再完成 35B/27B 部署配置准入和独立 24 次 pilot，冻结共同预算/版本并执行主矩阵。35B 已完成服务验收，27B 权重仍待落实。历史 Flash-Next 配置未按正式实验冻结且当前保持停用。云端服务与费用仍未确定，不启动收费调用。

## 最新模型库存

[MODEL_INVENTORY.md](docs/MODEL_INVENTORY.md) 与 configs/local_model_inventory.json 保存检查结果。35B 有 FP8、ModelOpt NVFP4、Fast、RedHatAI、kyaky 五套候选；权重约 20.97–34.89 GiB，均通过头部/索引和离线图文前处理检查。后续仅 NVIDIA ModelOpt NVFP4 完成全权重校验和 GPU 推理验证并启用，其余仍待测。现有 27B 是 Qwen3.6-27B，不能替代缺少的 Qwen3.8-27B。

## 模型优先级建议（部署前记录）

结合官方 benchmark、资源与项目范围，当前建议先验证 Qwen3.6-35B-A3B，再以 Qwen3.8-27B 作为第二主实验模型，Flash-Next 作为补充能力参照。详见 [MODEL_PRIORITY.md](docs/MODEL_PRIORITY.md)。这是部署/实验投入顺序，不是已实测的本机性能排名；Flash 的旧高内存配置也不是它的最低资源需求。本轮未启动、切换或下载模型，Flash 继续保持停止。

## Spark 专用 35B MoE 调研（部署前记录）

已找到 vLLM 官方 GB10 recipe、NVIDIA NVFP4 playbook，以及 agenticmarc、kelnei、MiaAI 等社区部署方案，记录于 [SPARK_QWEN36_OPTIONS.md](docs/SPARK_QWEN36_OPTIONS.md)。建议优先验证 NVIDIA ModelOpt NVFP4＋官方 vLLM 配置，社区 B12X 等路线作为后续对照。已核对视觉入口、默认模型及 benchmark 口径；公开文本速度不作为本机导航结果。本轮仅调研和文档更新，没有下载或启动模型，Flash 保持停止；35B GPU 验证仍待执行。

## 35B 单 agent 服务部署

NVIDIA NVFP4 三个权重分片及配置与官方 revision 1355db6a052410cfd62085d94b58866fd0f2c3c5 校验一致。最终服务 csci5551-qwen36 使用独立 Docker 容器，vLLM 0.28.0 / PyTorch 2.13 / CUDA 13 / FlashInfer 0.6.17，Marlin＋MTP3，固定 4 GiB FP8 KV、262144 上下文、单并发。引擎报告 KV 可容纳 336228 token，启动最低主机可用内存 74.16 GiB。Makefile、启动默认值和当前 task_server 已切到 qwen36_35b；Flash 保持停止。

基础验收 4 项通过：目标选择 JSON、思考推理、真实 Webots 图像分类/框格式、工具调用，见 results/model_validation/20261107T051918Z。首次宽泛图像探针返回 bbox_2d，保留为输出契约失败；明确 JSON 模板后通过。10 项项目测试仍通过。261888-token 输入实际完成并正确召回中间键值，耗时 159.10 秒，见 results/model_validation/20261107T051923Z；这是合成容量探针，不是通用长上下文能力 benchmark。

首次宿主环境预热发生 OOM；第二次由内存保护停止，随后发现宿主 vllm028 环境混用 PyTorch 2.11 与要求 2.13 的 vLLM wheel。隔离镜像已解决该组件混用，且避免了单独降级 FlashInfer Python 与 cubin 不一致的问题。过程证据保存在 .runtime/qwen36_deployment/。详见 [部署说明](docs/QWEN36_SPARK_DEPLOYMENT.md)。

最终检查：两次预热后的短文本请求各输出 512 token，端到端吞吐 86.33 / 79.37 token/s，首 token 0.170 / 0.177 秒；项目真实 ModelClient 的 approach＋bbox 契约通过。GPU 进程快照 29106 MiB（28.42 GiB），主机可用约 73.49 GiB；服务零重启、Flash 停止。证据见 results/model_validation/serving_measurement/。这是服务验收，35B 的完整物理导航 pilot 尚未执行。

## 两人协作 API 与 venv

用户确认组员已能通过 Tailscale 连接 Spark。已部署独立 Nginx 网关 csci5551-qwen-api，仅监听 100.100.1.71:8012，转发到现有 35B 后端；为 owner/teammate 分别生成凭据，不扩大推理并发或 KV。工作区 .venv、直接依赖和锁定文件、VS Code 解释器配置、文本/图像/SSE 客户端及客户端包已完成，见 [TEAM_API.md](docs/TEAM_API.md)。

Flash 两个容器和旧 qwen-lan-api 已停止且 restart=no，旧 Tailscale Serve HTTPS 转发已清除。没有发现额外 Flash systemd 单元；旧 vllm.service 实际是 35B FP8，原已 inactive/disabled，未误停其他项目服务。

实际验证：两份 key 的模型发现和同时提交的生成请求通过；无 key、错误 key、大小写变化被拒绝，后台管理接口不暴露；组员 key 的图像 SSE 通过。项目 ModelClient 通过鉴权入口返回合法 approach/bbox；venv 与 Humble 容器各 15 项测试通过，pip check 通过。证据在 results/team_api/，不把 Spark 访问自身 Tailscale IP 的测试当作组员电脑的入站 ACL 测试。已将连接确认命令交给组员使用说明，未自动发送凭据。

## 2026-11-07 交付前试运行

按组员收包流程，在隔离目录从 ZIP 创建全新 venv 并安装锁定依赖，模型发现与真实文本/中文 SSE/思考/图像/工具调用通过。受控故障注入复现并修复了三处客户端问题：提前 EOF 被当作成功、读取首事件前取消未关闭响应、未填写的环境变量触发 AttributeError。已补充明确错误退出、参数校验和流内错误处理。

修复后再次验证实际取消及后续请求，工作区 28 项、独立包内 13 项、Humble 中原有 15 项均通过。已增加可重复打包入口和 MANIFEST.json，更新 qwen-client.zip，凭据未改动且未进入包。当前模型/网关运行，Flash 和旧代理继续停止。完整记录见 [CLIENT_HANDOFF_CHECK.md](docs/CLIENT_HANDOFF_CHECK.md)，原始证据在 results/team_api/handoff_20261107/。组员电脑的入站 ACL、Windows/macOS 执行和正式导航 pilot 不属于本次已验证结果。

## 2026-11-07 本地仿真图像与 topic 实测

实际检查当前 Layout B、ROS_DOMAIN_ID=55。发现导航栈遗留此前心跳中断状态：bt_navigator 为 inactive，生命周期管理服务未及时返回。复用现有 Webots 进程，重启课程 ROS 容器并执行 resume 后，controller_server、planner_server、bt_navigator 均为 active，导航生命周期管理服务返回 success=true。机器人保持停止；本轮没有新增业务逻辑。

恢复后的 12 秒固定窗口采样结果：RGB topic 收到 8 帧、深度 26 帧、LaserScan 143 条、clock/odom/动态 TF 各 430 条；地图和静态 TF 使用发布器的 RELIABLE＋TRANSIENT_LOCAL QoS 后各收到锁存消息。地图为 220×284，共 62480 个栅格；局部和全局 costmap 均持续更新。静态 topic 不持续刷新属于预期，空闲时 cmd_vel 和 plan 没有新消息也属于预期。

RGB 为 640×480 rgb8，每帧 921600 字节，像素范围 41–217，已实际查看画面（当前正对电视）。深度为 640×480 32FC1，每帧 1228800 字节，有限像素占 95.62%，有限距离约 0.47–4.43 m。/observe 两次返回 ready=true，observation_id 从 730 增至 734，RGB/深度时间戳同步推进 0.64 秒。

保留现象：RGB 原始 topic 的订阅接收率偏低，单独 ros2 topic hz 约 1.6 Hz，同时采样多个 topic 时约 0.76 Hz，未达到相机设定的仿真时间 6.25 Hz；本轮没有定位其根因或调整传输配置。观察服务可返回完整的新帧，因此不把该现象误报为相机无图像，也不声称原始图像传输已经正常满帧。后续需要高帧率 topic 消费时再处理。

当前画面：[rgb.png](results/simulation_check/20261107/rgb.png)；固定窗口数据：[topics.json](results/simulation_check/20261107/topics.json)。同目录保留恢复前后日志。初次诊断的计数在服务采样期间继续更新，已注明统计窗口局限，频率以 topics.json 为准。本轮仅检查传感器和运行状态，没有执行正式导航 pilot。

## 2026-11-07 工作区与 ROS 接口结构文档

已按用户要求扩展 [structure.md](structure.md)，同时包含文件树、节点与源码映射、数据流、主要 topic 的消息类型/发布订阅关系/QoS、TF 坐标树、service/action 和模型 HTTP 入口。发布订阅关系已对照实际 ROS 图核对，特别注明相机由任务通过 /observe 取帧、/plan 主要用于展示、静态 topic 锁存以及空闲控制 topic 无消息的含义。本轮仅修改文档。

## 2026-11-07 项目源码与文档交接包

此前 qwen-client.zip 仅用于 API 客户端，不含 structure.md、PROGRESS.md 等项目文档。已另行准备 csci5551-room-memory-project.zip，包含当前源码、结构与 ROS 接口说明、进度、项目思想、AGENTS、README、docs/、地图、语义记忆、实验定义及 proposal。凭据继续单独交付，环境产物、模型权重和原始运行结果留在 Spark。交接说明见 [PROJECT_HANDOFF.md](docs/PROJECT_HANDOFF.md)。本轮未修改运行逻辑，也未自动向组员发送文件。

## 2026-11-07 集中交接目录

按用户要求将交接材料集中到 `/mnt/glinet/spark/Project/CSCI5551/`：当前项目源码与文档 ZIP、API 客户端 ZIP、已解压源码目录、交接 README，以及单独的组员凭据文件。源码包已包含本轮更新后的 structure.md、PROGRESS.md 和交接说明；凭据位于独立 credentials/ 目录，不嵌入源码或 ZIP。复制前目标目录为空，本轮不修改模型或仿真服务。

## 2026-11-07 开机服务与 GL.iNet LAN 地址修正

根据用户说明，将访问路径修正为组员经 GL.iNet 的 Tailscale 子网路由访问 Spark LAN IP。网关已从 100.100.1.71:8012 改到 192.168.8.140:8012；移除了启动脚本对 Spark Tailscale CLI 和 100.64/10 地址的依赖。配置、允许的远程 endpoint、客户端样例及两位成员凭据文件中的 base URL 已更新，API key 保持原值。

已安装并 enable 用户级 csci5551-qwen36.service，用户 Linger=yes；模型容器 restart=no，由 systemd 启动、停止和自动重试。已有 make model-start/model-stop/model-status 转交给该单元，首次容器创建可使用 --direct。

当前实际阻塞：运行内核为 7.0.0-1025-nvidia，modinfo 找不到 nvidia，nvidia-smi 失败；GPU 模块只安装在 6.17.0-1029-nvidia 下。服务已启用但无法加载模型，正确鉴权的 LAN 请求返回 502。sudo 需要密码，未安装驱动或重启整机。本轮不能声称推理恢复，也未做新的生成性能验证。

验证：systemd 单元语法通过、is-enabled=enabled、Docker 已 enable、用户 Linger=yes；28 项现有测试通过。新 LAN 监听已生效，无 key 返回 401，两份有效 key 均因后端不可用返回 502，证据见 results/team_api/lan_service_20261107/status.json。

交接同步受另一项重启状态影响：/mnt/glinet 当前未挂载，系统中未找到对应 fstab 或 mount 单元，原共享路径不可见。新版两个 ZIP 和已更新地址的组员凭据已在本地 .runtime/team_api/ 准备好；没有把文件写入未挂载的本地目录冒充共享盘同步。共享目录待挂载恢复后更新。

驱动修复进一步检查：官方 Ubuntu 软件源提供 linux-modules-nvidia-580-open-7.0.0-1025-nvidia；与 HWE 模块元包、nvidia-driver-580-open 一起模拟安装可解。计划会更新 15 个包、新装 2 个包，并移除旧 6.17 GPU 模块，将驱动更新到 580.178.04。具体原因、变更范围及需要管理员执行的步骤见 [GPU_DRIVER_RECOVERY.md](docs/GPU_DRIVER_RECOVERY.md)。目前只完成查询和模拟，没有实际安装驱动或重启。

## 2026-11-07 驱动恢复后的真实推理复测

用户完成修复并反馈服务运行后，实际检查确认内核仍为 7.0.0-1025-nvidia，匹配的 nvidia.ko 已存在，nvidia-smi 正常识别 GB10 / 580.178.04。Qwen 服务自 Chicago 20:02:36 起 active/running，enabled、Linger=yes、NRestarts=0；模型容器 OOMKilled=false。GPU 进程快照为 28876 MiB，systemd status 中的约 33 MiB 属于 docker attach 进程，不能用作模型占用。

本机 /health 和 /v1/models 均返回 200，上下文仍为 262144。运行现有 scripts/check_model_service.py，JSON 目标选择、带思考的路径推理、保存的 Webots 图像分类/框格式、工具调用四项通过；证据见 results/model_validation/20261108T023252Z/summary.json（目录使用 UTC，用户日期为 11 月 7 日）。本轮没有重复近 256K 容量探针。

从 Spark 访问 192.168.8.140:8012，两份成员凭据均完成模型发现及文字生成。组员凭据的图像 SSE 正常结束；首个宽泛提示返回泛化标签和 Markdown 数组，未满足所要求的对象格式，保留原响应。随后沿用已有明确类别及 JSON 模板，正确返回 television 和 bbox=[129,0,781,1000]。这验证保存图像的分类与输出格式，不替代实时仿真或导航 pilot。证据见 results/team_api/recovery_20261107/api.json、system.json、model.log。

已更新当前状态说明与模型库存，并刷新本地项目源码 ZIP；文档相对链接、JSON 和 diff 检查通过。未修改业务代码、模型参数或凭据。Flash 继续停止；课程 ROS 容器仍未启动；/mnt/glinet 仍未挂载，交接材料尚未同步到共享目录。组员电脑经 GL.iNet 的实际入站链路仍需从对方设备确认。

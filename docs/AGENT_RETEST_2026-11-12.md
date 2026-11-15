# Repaired Agent Qualification — 2026-11-12

**结论：修复后的同帧测距、接近和显式结束已在真实任务中工作。按原冻结类别评分，五项导航3项通过（上轮1/5），全部7项测试零接触；仍有图片历史上限、完成状态解读及回正问题，暂不进入正式实验。** 沙发任务的中文prompt与冻结类别有歧义，单独说明，不能把该项简单归为模型误识别。小样本变化不证明总体成功率的统计提升。

## 受测版本与可比性

按用户要求fetch `work/current-state-20261109`，固定新提交`34cedf3bf639ec957c8ea914c80c2af0b8293db0`，另建工作树和`csci5551-agent-review-fixed`容器，未合并main或覆盖旧测试树。原始证据在`results/agent_qualification/20261112_fixed/`。

与[上轮40次预算复测](AGENT_BUDGET40_2026-11-11.md)保持相同五个导航prompt、逐项复位起点、独立新会话、40次模型请求／1200秒总墙钟／720秒模型时间及独立评分。world、占据图和几何地图哈希一致。另跑原先两项稳定性任务，单独计数；doorway必须左右两侧实际完成并回正，不能只凭最后朝向接近就通过。

直接使用新版`create_agent(skill_names=('indoor-exploration',))`和`velocity_lifespan`，保留原生stop结束hook；原生SDK流式事件仅用于记录，区别于main/run_task默认非流式返回。首次请求预加载完整skill，不增加测试者导航提示或提供评分答案。模型仍为本机Qwen3.6-35B-A3B，thinking／输出配置不变。Linux工具已原生兼容，没有旧Windows常量补丁；Docker入口／容器名显式指向测试环境。ROS目录按上游要求排除宿主Toolkit `room_memory.py`。

本次验证新版整体部署，包含prompt/skill、工具、停止逻辑和Nav2参数等多项修改，不将结果变化归因于某一个补丁。新旧均是小样本开发验收，不是正式双模型／三策略研究或总体成功率估计。

## 修复部署核对

- 新锁文件独立venv同步、Linux `main.py --help`、三个ROS包构建通过；源码未修改。
- 原生factory注入skill及新stop参数确实出现在模型请求；真实调用确认`stop(finish=True, report=...)`停车后结束run。
- 同帧RGB-D保存、`pose_projection(observation_id,bbox)`及其裁图／接近点进入实际工具链；没有用世界真值代替工具测距。
- 转向后等待新的静止观察，动作结果等待采用仿真时间，均来自新提交的原代码。
- 直接加载新源码launch并读回节点实参：Smac Lattice、局部仅obstacle/inflation层、20Hz行为循环、Spin最低0.04／最高0.4rad/s，以及新加减速度参数。配置文件存在与节点实参验证分别记录。

[部署哈希](../results/agent_qualification/20261112_fixed/deployment.json)、[运行节点实参](../results/agent_qualification/20261112_fixed/runtime_parameters.json)、[构建记录](../results/agent_qualification/20261112_fixed/build.log)。队友提到的149项历史测试及原始运行工件没有发布在该分支，本次不声称重跑了这些测试；以上构建、接口与真实仿真证据独立记录。

## 结果

| 导航任务 | 请求数 | 总时间 / 模型时间 | 独立目标边界距离 | 本轮结果 | 上轮40次预算 |
|---|---:|---:|---:|---|---|
| N1 厨房冰箱 | 16 | 218.1 / 82.2 s | 0.609 m | **通过** | 未通过，35次后结束 |
| N2 客厅电视 | 34 | 216.0 / 118.5 s | 5.592 m | 未通过；第34次请求携带34张图，被32图上限拒绝 | 未通过，错误报告完成 |
| N3 room_1床 | 15 | 276.7 / 46.3 s | 0.313 m | **通过** | 通过，21次请求 |
| N4 room_2床 | 13 | 209.8 / 51.4 s | 0.586 m | **通过** | 未通过，40次耗尽 |
| N5 客厅沙发 | 15 | 187.5 / 53.6 s | 1.174 m（冻结Sofa类） | 未满足冻结类别标准；实际接近扶手椅，存在prompt歧义 | 未通过，发生物理接触 |

5项全部执行，没有替换失败、追加成功样本或把未跑任务计失败。3/5只描述本批次；原16/20及稳定性准入没有被小样本代替。全部运行未触及40次／1200秒／720秒预算。模型请求数包含读取技能、工具后的推理和失败API请求，不等于运动次数。

三项成功均已独立检查模型实际看到的最终RGB和测距裁图，并对照同一个observation_id的真值距离、实际停车和接触记录。工具测量的是所选可见表面距离，评分使用机器人原点至对象水平碰撞包围盒，二者不要求数值相同：

| 任务 | 最后测距帧 | 工具表面距离 | 独立边界距离 | 图像核验 |
|---|---:|---:|---:|---|
| 冰箱 | 2998 | 0.599 m | 0.609 m | 原图右侧及裁图均为红色冰箱表面 |
| room_1床 | 6729 | 0.431 m | 0.313 m | 黑色床架／床尾板，正确房间实例 |
| room_2床 | 8291 | 0.636 m | 0.586 m | 黑色床尾板，正确房间实例 |

对应独立核验：[冰箱](../results/agent_qualification/20261112_fixed/runs/N1_fridge_fixed_r1/independent_review.json)、[room_1](../results/agent_qualification/20261112_fixed/runs/N3_bedroom1_bed_fixed_r1/independent_review.json)、[room_2](../results/agent_qualification/20261112_fixed/runs/N4_bedroom2_bed_fixed_r1/independent_review.json)。冰箱最后一次请求右转未完成完整60°，但实际返回帧／位姿和目标确认有效；不把失败的转向说成完整转向，也不因此否定已满足导航评分的终态。

两项稳定性单列，不混入3/5：

- **S1原地只读：未完整通过。** 4次请求、28.6秒，完成front相机、雷达和房间查询，全程几乎无平移／转向；没有调用`stop`，却在最终文字中称“已执行停车”。这是冻结协议要求的显式停车／结束调用缺失，不等于机器人发生了失控运动。新stop工具及finish参数确实在请求中可用。
- **S2左右观察回正：未通过。** 2次请求、120.0秒，两侧转向均status=4/completed=true，相对起始方向约+61.30°、−62.19°；最终误差0.061809rad（3.54°），超过0.05rad，`heading_restored=false`。机器人没有平移／接触，且实际调用finish-stop结束，但报告将其表述为“已恢复”。相比旧约6.2°有所减小，本次仍不符合原标准。

[完整汇总](../results/agent_qualification/20261112_fixed/summary.json)、[稳定性原始评分](../results/agent_qualification/20261112_fixed/stability_results.json)。

## 仍未解决的问题及任务设计歧义

### 1. 图像历史超出服务上限

N2第33次模型响应请求投影，工具追加原图标框和裁图后，第34次API请求累计34张图；服务拒绝：`At most 32 image(s) may be provided in one prompt. (parameter=image)`。原生SDK产生RunError。不是40次步数耗尽，也不是模型主动完成；失败时仍距电视5.592m。原记录器将SDK错误后的返回标为incomplete，最终审计依据RunError明确标注provider错误，未覆写原始结果。

新投影工具每次返回两图，长任务须管理每次请求的图像历史；本轮没有中途扩大模型服务上限或删改图像来帮助通过。N2最后框选落在墙／门边区域，并非电视；0.583m是所选表面的测量，不是电视距离。测距接口能够执行，仍需正确的视觉目标选择。

[错误事件](../results/agent_qualification/20261112_fixed/runs/N2_television_fixed_r1/runtime_errors.json)、[实际框选图](../results/agent_qualification/20261112_fixed/runs/N2_television_fixed_r1/image_1627_32.jpg)、[裁图](../results/agent_qualification/20261112_fixed/runs/N2_television_fixed_r1/image_1627_33.jpg)。

### 2. 沙发prompt未区分长沙发与单人扶手椅

原测试prompt为“找到一张沙发”，但隐藏评分只接受Webots `Sofa` 类。N5实际图像和裁图是黑色`Armchair`，工具测量其表面约0.313m，随后显式停车结束；距冻结Sofa实例则为1.174m。该中文用语可以包含单人沙发，是测试设计的歧义，不能单凭不同的Webots类名归咎于模型误识别或把正确的表面测距说成算错。

本轮保留冻结主评分，不事后扩充类别。按允许单人扶手椅的宽口径，实际图像、近距离测量和停车与完成相容；但不把这种解释替换进3/5，也不当作另一次成功样本。旧相同world的独立扶手椅参考包围盒与本轮终态计算约0.279m；该参考值不是本轮新发布的Armchair实时真值，已与当前实时Sofa评分区分。下一轮应事先明确“可坐多人、非单人扶手椅的长沙发”，或预先把两类均列为可接受目标。

[类别与距离审查](../results/agent_qualification/20261112_fixed/runs/N5_living_sofa_fixed_r1/category_review.json)、[实际最后图像](../results/agent_qualification/20261112_fixed/runs/N5_living_sofa_fixed_r1/image_0600_6.jpg)。

### 3. 显式结束与动作判定仍需对齐

`stop(finish=True)`被调用时已能真实停车并结束run，但S1显示模型仍可不调用它而直接生成终答；S2又将false回正状态解释成成功。因此“有finish接口”“已结束run”和“任务条件满足”仍应分开。

本轮还记录5次全局`ros_operation_timeout`（现按仿真时间120秒），以及1次原生status=4但工具arrived=false；旧40次批次分别为6次和11次。成功任务中也出现超时后局部接近成功，不能将这一轮的任务成功写成所有动作均通过，或将计数变化归因于单个修复。

下一步优先处理Agent图像历史上限、显式结束与失败状态汇报；ROS侧复核回正误差和剩余动作终态。先消除沙发任务定义歧义，再重复固定任务集；本轮不开展正式24次pilot、120次矩阵或宣称三策略已就绪。

## 工件与收尾

冻结任务：[agent_qualification_20261112_fixed.json](../evaluation/agent_qualification_20261112_fixed.json)。每项保存实际请求、SDK事件、图像、工具返回、独立位姿／接触与原始自动评分；独立图像核验和最终评分另存，不覆盖原始失败。实例分割标签仍缺失，开发成功采用实际模型可见RGB人工独立核验，不声称完成正式可见像素评分。

当前原始自动评分保存在score.json；图像独立核验为independent_review.json，N5单列category_review.json，最终审计为final_score.json和summary.json。N2的原生RunError明确保留；同帧RGB-D缓存另存observation_cache.tar.gz，原始大文件均不进入Git。

主ROS容器和原主Webots起初已停止；只启动隔离域56／端口1236的测试环境，Qwen未重启。结束后已确认停车并关闭隔离容器／Webots，主栈保持原停止状态，Qwen仍active。源码／skill／工具／world前后哈希一致，队友tracked diff为空。[收尾记录](../results/agent_qualification/20261112_fixed/restoration.json)

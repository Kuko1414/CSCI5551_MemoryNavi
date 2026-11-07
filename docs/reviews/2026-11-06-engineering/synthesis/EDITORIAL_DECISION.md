# Selective Room Memory 工程计划审查决定

**决定：Major Revision（大修；问题均可在现有研究范围内修复）。** 同模型下完整记忆与选择性记忆的核心比较可以保留。正式实验冻结前，需要把预算、三策略动作权限和独立评分写成可重复执行的协议；当前材料还不足以冻结全部拟议比较。

审查对象是 CSCI5551 的实施前工程计划 v1.1，不是有结果的投稿论文，也不是课程成绩评定。当前用户约束优先于历史 proposal；没有结果符合现阶段预期。没有正式课程评分表或场所标准绑定，故保留 `criteria_binding_unavailable` 与 `calibration_status: NOT_CALIBRATED`。本决定不声称已发现数据泄漏、错误评分或运行故障。

## 决定依据与合约审计

受审材料的主要优点是研究边界明确：实际跨房间导航承担成功证据，语义决策与几何执行／评分分离；主要比较在同一部署配置内进行，跨模型只描述实测配置；失败、耗尽和小样本边界均已进入计划。EIC、方法、领域和系统视角的原始优点完整保留在 [子主张清单](subclaim_inventory.json)，并不表示工程已经验收。

| 席位与原始报告 | 有资格的维度原始评分 | 主要问题范围 |
|---|---|---|
| [EIC](../phase2/eic.md) | D5 warn；D6 warn | 成本主结论、延期规则和 pilot 命名；3 个 Minor |
| [R1 方法](../phase2/methodology.md) | D1 block（repairable）；D3 warn | 预算、接口、评分与分析；3 个 Major、4 个 Minor |
| [R2 领域](../phase2/domain.md) | D2 block（repairable） | 无记忆接口、规则对照及局部定义／书目；2 个 Major、4 个 Minor |
| [R3 系统视角](../phase2/perspective.md) | D4 warn | 共同探索、接地与系统接口；2 个 Major、3 个 Minor |
| [DA](../phase2/da.md) | D3 block（repairable） | 对照的替代解释；2 个 Major、1 个 Minor，CRITICAL 为空 |

只计各维度有资格且实际评分的席位，保留原始评分与严重度。D3 的 R1 warn 与 DA block 不取平均；维度审计取最差值。F1 不触发，无 fatal block；F2 因 D1、D2、D3 的合法 block 触发。F3 也触发：D1、D2、D3、D6 均满足各自席位的 warn-or-worse 多数量词，其中 D3 的两席都达到该阈值。F4 不触发，D4 只有 warn；F5 触发；F0 不触发。F2 的严重度 90 高于其余已触发条件，决定为大修。

```text
dimension_verdicts: [D1=block, D2=block, D3=block, D4=warn, D5=warn, D6=warn]
fired_conditions: [F2, F3, F5]
da_critical_adjudications: []
editorial_decision=major_revision
```

## 共识、分歧与仲裁

共识以 **四个非 DA 席位**为固定分母；沉默不算赞同，置信度不加权。26 个子主张中，1 个为 CONSENSUS-3，2 个为 2/4 corroborated，2 个为 SPLIT，其余 21 个为 1/4 单席意见，没有 CONSENSUS-4。单席问题仍可凭直接证据成为必要修补，不借用面板共识来放大其分量。

- **SC-06 / REV-005，CONSENSUS-3**：R1、R2、R3 均要求共享无语义观察点来源和探索入口；EIC 沉默。DA M2 另有佐证，不增加分母。
- **SC-07、SC-08 / REV-006、REV-007，2/4 corroborated**：R1、R2 支持对象权限及当前视觉目标表达；EIC、R3 未对这些更窄子主张单独表态。路线图 schema 缺少 2/4 枚举，因此以 `SINGLE-VERIFIER` 作为低于共识门槛的传输标签；实际两席佐证、逐项严重度和置信度均保留，不能读作只有一席发言。
- **SC-10 / REV-009，SPLIT**：R1 W3 的完整评分契约为 Major，R2 W4 的局部可见性定义为 Minor。[EIC 仲裁 §1](eic_arbitration.md) 保留原始差异，把共同可见性／同步问题交叉引用，并要求正式冻结前完成完整评分规则；无须推定已有错误标签或新增识别模型。
- **SC-14 / REV-013，SPLIT**：R1 W7 为 Minor，R2 W2 与 DA M1 为 Major。[EIC 仲裁 §2](eic_arbitration.md) 认可归因缺口，但将必要行动限定为处理补充比较的范围：若保留，先说明替换环节；若暂缓，撤去依赖它的 VLM 额外作用结论。该项不会单独阻断三策略记忆主比较。
- **成本口径与预算不是同一子问题**：EIC W1 的 Minor 讨论主结论，R1 W1 的 Major 讨论资源约束。[EIC 仲裁 §3](eic_arbitration.md) 要求分别验证，二者不互相抵消。R3 W4 的计量说明另列，未把相关内容自动算作对整个预算问题的赞同。

下表只列三项代表性阻断，按来源顺序排列；完整必要项在后文。它们约束正式实验可解释性，不是对所有基础设施编码的禁令。

| 传输编号 | 代表性阻断 | 来源及证据锚点 | 对应路线图 |
|---|---|---|---|
| R2 | 同预算无法唯一计算和执行 | R1 W1；text: 工程计划 B6 第 2 段，“取 pilot 累计在线推理成本 P90 的 1.25 倍” | REV-004 |
| R3 | Task-only 的合法共同探索入口未定义 | R1 W2、R2 W1、R3 W1；absence: 工程计划 B3–B4 策略与动作接口 | REV-005 |
| R6 | 同一终止记录的成功标签尚未唯一确定 | R1 W3；text: 工程计划 B7 第 1 段，“当前相机能看到正确实例，无碰撞且未超预算” | REV-008，连同 REV-009 |

## 修订范围与源序

[机器路线图](revision_roadmap.json) 共 23 项：10 项 `must_fix`、13 项 `should_fix`。序号严格按 EIC、R1、R2、R3、DA 及源条目／子主张位置排列；R 与 S 编号是传输引用，**不表示工作优先级**。必要项表示正式冻结或相关比较前的协议条件；建议项保持各席位提出的局部完善范围。来源严重度与编辑义务是不同字段，例如 Minor 可以因其限定主结论而成为必要说明，不能因此改写为 Major。

基础容器、驱动、TF、Nav2 和确定性目标闭环可以在未来实施阶段推进；最终可见性阈值、预算数值和补充对照范围不构成统一开工条件。相关模块仍需遵守已确定的信息隔离、停止、来源记录和证据真实性边界。本轮授权限于文档与审查，本决定没有启动代码实施、修改计划或替作者接受路线图。

### Required Item Details

#### R1 — 明确低成本主结论（REV-001）

SC-01；1/4 单席意见；原始严重度 minor；来源 EIC W1；Confidence 5/5（可直接核对所给文本的指标与贡献表述。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md §B1、§B6、§B7 — expected 用于低成本主结论的首要成本量及指标冲突时的结论规则; checked 研究假设、预算规则、指标与分析段落，以及 PROJECT_INTENT.md §6–7

最小修补：在正式实验冻结前指定主要成本量、单位和比较范围，并说明相反指标变化时逐项、有限表述；与预算口径核对。

- **Acceptance criteria**: 两组相反方向的指标示例可唯一确定允许的结论；示例单列为口径检查，不计入实验结果。

范围：section，§B1、§B6–B7；未处理影响：对应结论仍缺少支持（B1 低成本主结论）。

#### R2 — 固定共享预算协议（REV-004）

SC-04、SC-05；1/4 单席意见；原始严重度 major；来源 R1 W1；Confidence 5/5（预算定义缺口由计划明确标出，直接影响公平比较。）。

**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md B6，第 2 段；“取 pilot 累计在线推理成本 P90 的 1.25 倍”；“该公式、分位数口径和失败 pilot 的处理尚未验证”

最小修补：在正式冻结前明确样本池、P90 算法、取整及截断顺序、失败／耗尽 pilot、计时范围、在途取消和终止优先级；预算共享范围须与跨配置主张一致。最终数值可在独立 pilot 后冻结。

- **Acceptance criteria**: 同一组正常、失败和临界超时记录唯一重算预算上限；失败不静默剔除，在途请求超限处置确定且可回放。

范围：section，§B6 预算段；未处理影响：对应方法仍无法唯一复现（B6 共享预算）。

#### R3 — 闭合公共几何探索入口（REV-005）

SC-06；CONSENSUS-3；原始严重度 major；来源 R1 W2；R2 W1；R3 W1；DA M2；Confidence 4/5（可确认材料缺少操作定义，不能据此断定实现已经泄漏。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md B3–B4 的策略与动作接口说明 — expected 三策略可读字段、候选 ID 来源、工具响应及探索和观察权限的对应表; checked B3 接口与接地段、B4 策略表及回退段、PROJECT_INTENT.md §3 和 §7

最小修补：补共享观察点来源与探索入口契约；观察点由已知几何和当前公开观察产生，Task-only 与记忆未命中分支共用，不按任务提供正确目标观察点。

- **Acceptance criteria**: 目标初始不可见时 Task-only 可合法跨房间搜索；未命中分支使用同一几何能力；仅更换隐藏答案不改变候选或探索逻辑。

范围：section，§B3–B4；未处理影响：对应方法仍无法唯一复现（B3–B4 共同几何探索）。

#### R4 — 列明语义信息与工具权限（REV-006）

SC-07；2/4 corroborated；低于共识门槛；原始严重度 major；来源 R1 W2；R2 W1；DA M2；Confidence 4/5（可确认材料缺少操作定义，不能据此断定实现已经泄漏。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md B3–B4 的策略与动作接口说明 — expected 三策略可读字段、候选 ID 来源、工具响应及探索和观察权限的对应表; checked B3 接口与接地段、B4 策略表及回退段、PROJECT_INTENT.md §3 和 §7

最小修补：列出三策略可读字段、语义对象 ID 的授权来源、工具响应与错误反馈；保留公共几何能力与合法语义记忆差异，固定公共观察和有限历史规则。

- **Acceptance criteria**: 同一任务三策略的脱敏请求和响应可追溯字段来源；隐藏对象表／评分答案的标记不出现在模型、检索器或在线工具／错误输出中。

范围：section，§B3–B4；未处理影响：对应方法仍无法唯一复现（B3–B4 信息权限）。

#### R5 — 绑定当前视觉目标和观察记录（REV-007）

SC-08；2/4 corroborated；低于共识门槛；原始严重度 major；来源 R1 W2；R2 W1；Confidence 4/5（可确认材料缺少操作定义，不能据此断定实现已经泄漏。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md B3–B4 的策略与动作接口说明 — expected 三策略可读字段、候选 ID 来源、工具响应及探索和观察权限的对应表; checked B3 接口与接地段、B4 策略表及回退段、PROJECT_INTENT.md §3 和 §7

最小修补：定义未建档当前目标的区域表达，以 observation ID 和时间戳绑定图像及动作；三策略采用共同观察取得和几何接地入口，允许不同轨迹得到不同帧。

- **Acceptance criteria**: 同一图像区域经三策略走同一接地路径，日志能对应合法观察记录；Task-only 无须获得远处对象表即可表达当前目标。

范围：section，§B3 当前观察接口；未处理影响：对应方法仍无法唯一复现（B3 当前视觉目标表达）。

#### R6 — 冻结可重评分的成功谓词（REV-008）

SC-09；1/4 单席意见；原始严重度 major；来源 R1 W3；Confidence 5/5（成功谓词已列出，但关键判定边界没有操作定义。）。

**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md B7，第 1 段；“当前相机能看到正确实例，无碰撞且未超预算”；“独立评分器检查实例、距离、视野和遮挡”

最小修补：在正式冻结前把主动停止、距离边界几何、全程或指定时段碰撞事件、预算边界及终止状态写成可重评分布尔规则，并保存必要事件。与 REV-009 共同形成单一评分契约。

- **Acceptance criteria**: 距离边界、错误同名实例、未主动停止、途中碰撞和临界超时案例的预期标签明确，同一保存记录重复评分一致；验收案例不计正式成绩。

范围：section，§B7 成功定义；未处理影响：对应方法仍无法唯一复现（B7 成功标签）。

#### R7 — 明确可见性与停止时刻（REV-009）

SC-10；SPLIT；原始严重度 major；来源 R1 W3；R2 W4；Confidence 5/5（成功谓词已列出，但关键判定边界没有操作定义。）。

**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md B7，第 1 段；“当前相机能看到正确实例，无碰撞且未超预算”；“独立评分器检查实例、距离、视野和遮挡”

最小修补：依 EIC 仲裁，在独立 pilot 上冻结停止帧／位姿对应及可见性方法和阈值；实例真值仅供评分器，实例掩码面积只是一种可选实现。保留 R1 Major 与 R2 Minor 的原始差异。

- **Acceptance criteria**: 完全遮挡、边缘微露及清晰可见案例标签可复核；图像与终止位姿对应；模型输入保持普通 RGB，阈值不按正式成功率选择。

范围：section，§B7 可见性与时间对应；未处理影响：对应方法仍无法唯一复现（B7 可见目标标签）。

#### R8 — 处理规则对照范围与归因（REV-013）

SC-14；SPLIT；原始严重度 minor；来源 R1 W7；R2 W2；DA M1；Confidence 4/5（对照目的明确，但算法、覆盖配置与职责边界尚未定义。）。

**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md B6，第 4 段；“另拟 20 次规则检索对照，以同一记忆和执行器检查 VLM 的额外作用。”

最小修补：正式冻结前记录是否保留该补充比较及对应结论。保留时，在既定 20 次内定义被替换环节、输入输出、任务／重复配对、排序和平局、回退及共同确认／停止；暂缓时撤去依赖它的结论，不阻断主记忆比较。

- **Acceptance criteria**: 若保留，一条配对任务轨迹能指出唯一目标选择变化并保留误选／确认失败；若比较整条无 VLM 管线，结论限于系统差异。若暂缓，未运行数量与不可作出的结论明确。

范围：section，§B6 补充规则对照；未处理影响：对应结论仍缺少支持（B6 VLM 额外作用）。

#### R9 — 固定搜索状态和耗尽终态（REV-018）

SC-19；1/4 单席意见；原始严重度 major；来源 R3 W1；Confidence 5/5（可直接核对动作接口与无记忆输入的说明缺口。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md §B3–B4 的模型动作与探索分支 — expected 无先验语义情况下的观察点来源、合法动作及探索终止规则; checked 工程计划 §B3、§B4、§B8，PROJECT_INTENT.md §3、§7

最小修补：在共同几何动作契约内固定搜索点排序、访问记录、不可达点处理和探索耗尽终态，不新增学习式探索器。

- **Acceptance criteria**: 无记忆、检索命中和完全未命中三个调试回合均由合法状态进入明确终态，完整请求／响应可解释每个观察点来源。

范围：section，§B4 几何探索状态；未处理影响：对应方法仍无法唯一复现（B4 探索终态）。

#### R10 — 定义 RGB 区域的几何接地（REV-019）

SC-20、SC-21；1/4 单席意见；原始严重度 major；来源 R3 W2；Confidence 5/5（材料声明使用深度接地但未给出其数据契约。）。

**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md §B3 的图像目标接地路径 — expected 深度来源、RGB 配准与时间对应、无效深度处理及接近姿态生成规则; checked 工程计划 §A、§B3、§B7、§B8，PROJECT_INTENT.md §3、§7

最小修补：定义实际深度来源、相机内外参、单位、像素对应及时间戳，将 RGB／深度／位姿绑定为观察记录；明确区域深度选择、无效拒绝／再观察和可达基座位置及朝向规则。深度只给几何代码。

- **Acceptance criteria**: 独立调试中检查多距离／朝向投影与接地误差、可达性和视野；错位深度、过期图像和遮挡会触发拒绝或新观察。容差冻结，在线接地不读取评分器实例坐标。

范围：section，§B3 图像区域接地；未处理影响：对应方法仍无法唯一复现（B3 RGB 区域至可达接近姿态）。

### Suggested Revisions (Should Fix)

以下 S1–S13 也按机器路线图中的来源顺序列出，全部为 `should_fix`，不夹带新增主实验要求。每条原始 Confidence 的能力依据、完整 absence 检查范围、typed cost scope 及未处理后果保存在同 ID 的机器条目中；下表保留严重度、证据、置信度、行动与验收要点。

| 传输编号／子主张 | 来源、原始严重度、Confidence | Evidence Anchor | 最小建议 | 验收要点 |
|---|---|---|---|---|
| S1 · REV-002 · SC-02 | EIC W2；minor；4/5 | absence: docs/ENGINEERING_PLAN.md §B8 | 补充里程碑退出条件、补充项目暂缓规则和未完成配对矩阵的披露方式；改变已确定研究范围仍需用户依据。 | 基础导航延期和模型部署失败两种情形均能给出明确的报告边界，不把演示或部分矩阵记为全部完成。 |
| S2 · REV-003 · SC-03 | EIC W3；minor；5/5 | text: docs/ENGINEERING_PLAN.md §B6 首段；“主实验两模型 × 三策略 × 四任务 = 24 次。” | 将 24 次表述为两候选主实验模型的 pilot，保持数量不变。 | pilot 24 次、正式 120 次和补充对照分别列示；pilot 不进入正式成功率分母。 |
| S3 · REV-010 · SC-11 | R1 W4；minor；4/5 | text: docs/ENGINEERING_PLAN.md B7，第 3 段；“单列共同成功任务上的配对成本差异”；“不能据此直接宣称统计等价。” | 按任务与重复编号配对，列双方成功、仅一方成功、双方失败；共同成功成本与全运行成功／耗尽并列，明确条件性结论。 | 输出覆盖所有配对及失败；失败短耗时不解释为效率收益，终止时间不冒充完成时间，共同成功结果不外推全部任务。 |
| S4 · REV-011 · SC-12 | R1 W5；minor；4/5 | absence: docs/ENGINEERING_PLAN.md B2、B5–B6 的运行与计时说明 | 同模型内按任务和重复使用随机或平衡策略顺序，保存种子、统一预热及异常负载处置；无需每次切换模型。 | 运行表不存在某策略总先运行的固定绑定；预热一致，异常和重跑保留原始记录与原因。 |
| S5 · REV-012 · SC-13 | R1 W6；minor；5/5 | text: docs/ENGINEERING_PLAN.md B7，第 4 段；“统计以十个任务为分组单位，保留两次重复相关性。报告每图结果与不确定性” | 明确两次重复的解码／环境种子、任务内汇总及一种保留相关性的报告办法；可用透明描述性汇总；若重抽样，将任务配对及两次重复整体处理并说明布局分层。 | 分析输入保留任务 ID、重复 ID、布局和全部失败；不把 20 次视为 20 个独立任务，区间解释限于小型任务集。 |
| S6 · REV-014 · SC-15 | R2 W3；DA Minor；minor；5/5 | text: docs/ENGINEERING_PLAN.md §B4；§B3；“默认前两个候选房间”；“Layout A：三房间受控场景” | pilot 与正式日志记录实际注入房间、对象、拓扑边、tokens 及相对全量比例；独立 pilot 冻结配置，保留可能退化为全量的任务。 | 能区分没有信息删减与删减后无收益；未按正式成功结果替换任务，不强制扩图或要求收益为正。 |
| S7 · REV-015 · SC-16 | R2 W3；minor；5/5 | text: docs/ENGINEERING_PLAN.md §B4；§B3；“默认前两个候选房间”；“Layout A：三房间受控场景” | 给出必要连接的确定性规则，可由当前位置与所有候选之间的共享几何图计算；不得先读取隐藏正确实例确定唯一通路。 | 相同公开当前位置、候选与几何图得到相同连接；改变隐藏正确实例不改变连接选择，日志记录选中边。 |
| S8 · REV-016 · SC-17 | R2 W5；minor；5/5 | text: CSCI_5551_RoomMemory_Proposal.pdf，References [2]；“vol. 12, pp. 157–173, 2023” | 在计划追加后续报告／勘误说明：保留原 PDF，在纠错记录和后续报告将该 TACL 第 12 卷 157–173 页论文年份改为 2024，并核对 DOI。 | 后续书目与 https://aclanthology.org/2024.tacl-1.9/ 一致；原始 proposal PDF 不改写。 |
| S9 · REV-017 · SC-18 | R2 W6；minor；5/5 | text: CSCI_5551_RoomMemory_Proposal.pdf，References [12]；“Qwen3.5.” | 追加后续报告引用说明：保留原 PDF，分别引用当前两款官方模型卡，并把真实 checkpoint revision、量化与服务身份关联至运行 manifest，不恢复 Qwen3.5 方案。 | 报告引用与运行 manifest 中基座名称一一对应；Qwen3.6-27B 不被当作 Qwen3.8-27B；历史 PDF 保持原样。 |
| S10 · REV-020 · SC-22、SC-23 | R3 W3；minor；4/5 | text: docs/ENGINEERING_PLAN.md §B3；“补齐 `map → odom → base_link`、相机/激光 TF 和里程计” | 补 TF、里程计、相机／深度、障碍观测和时钟的唯一发布者／坐标／更新表；定义取消旧任务、复位、时间回跳与缓存处理、等待新观测和定位就绪的事务。 | 连续两次复位及一次容器重启保持同一位置到地图坐标的一致映射；无旧回合观测复用、TF 重复发布者或持续查询失败。 |
| S11 · REV-021 · SC-24 | R3 W4；minor；4/5 | text: docs/ENGINEERING_PLAN.md §B7；“检索与累计推理时间、进程及系统峰值内存” | 定义成本项起止事件、计时器、单位与聚合；预算用固定单调墙钟，分项不重复计入；导航同时保留墙钟／仿真时间及实时比例。区分客户端等待、服务端处理、上下文／图像处理和序列化。 | 可控延迟、失败重试及模型切换的原始事件能重算累计成本；冷启动／预热单列。计量检查不算真实导航结果。 |
| S12 · REV-022 · SC-25 | R3 W4；minor；4/5 | text: docs/ENGINEERING_PLAN.md §B7；“检索与累计推理时间、进程及系统峰值内存” | 说明内存采样对象、工具、间隔及是否包含 Webots／服务；保留服务端 usage 来源，视觉 tokens 无法可靠取得时标为未测。 | 峰值记录可对应进程和采样范围；文本／视觉 token 来源可核查，缺失值不猜补。 |
| S13 · REV-023 · SC-26 | R3 W5；minor；4/5 | text: docs/ENGINEERING_PLAN.md §B4；“停止、取消、超时与传感器失效时终止运动。” | 以回合标识关联任务、观察及 Nav2 目标，终态不可复活；定义取消、速度超时／看门狗、停止确认与新任务解锁，迟到结果丢弃或仅记录；停止等待不依赖仿真继续前进。 | 导航取消、模型挂起、传感器中断和旧响应迟到时检查速度与活动目标；冻结停止延迟，终止后无新非零运动命令，保留失败注入记录。 |

历史 TACL 年份更正与模型引用维护只进入后续报告／勘误文档；路线图仅提出在工程计划对应块后插入说明，**没有授权或建议改写原始 PDF**。其外部核查依据沿用 R2 原报告，本综合未再次联网核验。

## Review Panel Provenance (#540/#740)

依据 [面板来源记录](../panel_provenance.json) 与 [机器载体](../panel_provenance_carrier.json)，六轴分别披露：

| 轴 | 值 | 含义边界 |
|---|---|---|
| role_separated | true | 五个席位记录了不同角色 |
| fresh_context | true | 仅限 `within_panel_attempt_only`；不证明相对重试或历次审查的新上下文 |
| blind_to_peer_outputs | true | 各席位提交原报告前未见同行输出；后续 EIC 仲裁独立记录 |
| model_family_distinct | unknown | 服务实际模型家族证据不完整 |
| provider_distinct | false | 已记录提供方均为 OpenAI，无跨提供方多样性 |
| human_distinct | false | 没有两名可问责的人类评审身份 |

`independence_claim: not_computed_from_personas`。不能把角色区分折叠为“独立评审”分数。原生派发请求选择了 `gpt-6-astra`，但实际服务模型的精确身份没有独立证明，不能据请求配置补写家族轴。没有启用跨提供方或跨模型决定复核。

> Model-family provenance is incomplete; cross-family separation is unknown, so correlated-error risk cannot be ruled out.

这是来源协议规定的相关错误披露；即使各席位隔离提交，也不能据此排除共同错误。本包继续为 NOT_CALIBRATED。

所有必要项与建议项均为评审提案。后续作者应按每个 REV ID 明确回应和说明证据；未回应或拒绝的项保持可见，不自动写入 `will_address`，也不推断任何修改授权。精确块范围绑定于派生标注审查副本，原工程计划与历史 proposal 均未被本综合修改。没有新增 ROS／Webots／模型 benchmark 或导航结果，未来验收案例和口径示例也不能当作正式实验成绩。


## Attachment: Suggested-Reference Check (advisory, #1001)

未运行：本轮未请求对评审建议文献进行程序化核验。

## Attachment: Reviewer Claim Check (advisory, #1002)

未运行：当前原生子代理接口不能关闭工具与文件访问，未满足该附件要求的无工具隔离条件。

## Attachment: Acronym Check (advisory, #849)

### 縮寫檢查（僅供參考，不必回覆）
範圍：正文（部分）
此檔沒有：英文摘要、中文摘要。

| 範圍 | 行 | 問題 | 縮寫 | 次數 |
|---|---|---|---|---|
| 正文 | 3 | 未定義 | ARS | 1 |
| 正文 | 5 | 未定義 | INTENT | 1 |
| 正文 | 10 | 未定義 | ROS | 1 |
| 正文 | 11 | 未定義 | JSON | 3 |
| 正文 | 11 | 未定義 | RGB | 1 |
| 正文 | 13 | 未定義 | A3B | 2 |
| 正文 | 13 | 未定義 | VLM | 2 |
| 正文 | 24 | 未定義 | ID | 4 |
| 正文 | 25 | 未定義 | ARM64 | 2 |
| 正文 | 30 | 未定義 | GB10 | 1 |
| 正文 | 50 | 未定義 | TF | 2 |
| 正文 | 100 | 未定義 | MoE | 1 |

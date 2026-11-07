contract_role: domain
## Dimension Scores

### D1: methodology_rigor
score: not_assessed

### D2: domain_accuracy
score: block
trigger: "关键概念混淆，或重要能力主张缺乏必要依据，需实质补证或修改方案才能消除。"
block_class: repairable

### D3: argumentative_coherence
score: not_assessed

### D4: cross_disciplinary_relevance
score: not_assessed

### D5: writing_and_structure
score: not_assessed

### D6: venue_fit_and_contribution
score: not_assessed

## Review Body

criteria_binding_unavailable
NOT_CALIBRATED

本席审查实施前工程计划的领域定义与技术解释，以 v1.1 和当前研究边界为准。D2 的可修复阻断主要来自 W1、W2：三策略的语义动作接口以及规则对照替换的决策环节尚未明确，因而还不足以冻结所声称的比较。没有发现足以否定研究方向的致命领域错误；尚无课程导航结果符合当前阶段，不能据此扣分。以下不判断任何发表场所或正式课程评分准则的符合性。

### S1: 语义目标与可执行导航位置的分工准确

**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md §B3，“目标位置和机器人可停靠位置分别表示。”

计划将对象或图像区域的语义选择交给模型，将深度、TF、可达接近点和 Nav2 执行交给代码；§B7 再由独立评分器核查实际停止状态。这保留了对象目标导航的物理到达要求，避免把正确回答对象名称当作导航成功。§B4 也没有把静态拓扑连通性等同于执行时的安全保证。

### S2: SENT-Map 的借鉴范围与新颖性措辞克制

**Evidence Anchor**: text: PROJECT_INTENT.md §4，“其论文也讨论了地图规模和长 JSON 的限制。”

核对原文后，JSON 图表示、人工修订、依已有节点和技能执行，以及复杂环境中 JSON 扩张的局限，均有依据。房间级选择的收益仍需本项目实测，现有材料没有将 JSON 本身或首次提出该思想作为贡献。SENT-Map 的导航节点也不应在实现时直接等同于房间节点；当前材料允许提取表示思想，未声称两者完全相同。[SENT-Map v1，§III-B–D、§V](https://arxiv.org/html/2511.03165v1)

### S3: 跨模型解释已经纠正参数规模混淆

**Evidence Anchor**: text: PROJECT_INTENT.md §6，“Qwen3.8-27B 为稠密模型。”

官方卡支持 Qwen3.6-35B-A3B 的语言模型为 35B 总参数、3B 激活参数，以及 Qwen3.8-27B 的稠密结构；两者均有视觉编码器。计划将跨模型结果限定为具体部署配置比较是合适的。三张官方卡也提供关闭 thinking 的用法，但这只支持默认参数的可行性，仍须在拟用后端验证实际生效，不能替代 Spark 实测。[35B-A3B 模型卡](https://huggingface.co/Qwen/Qwen3.6-35B-A3B)、[27B 模型卡](https://huggingface.co/Qwen/Qwen3.8-27B)、[Flash-Next 模型卡](https://huggingface.co/Qwen/Qwen3.8-Flash-Next)

### W1: Task-only 的合法探索与目标确认接口尚未闭合

**Severity**: Major
**Evidence Anchor**: absence: docs/ENGINEERING_PLAN.md §B3–B4 的三策略动作接口 — expected 无先验语义记忆时观察点候选的生成规则，以及当前图像目标与合法动作的绑定规则; checked §B3 的 ID/图像区域输出说明、§B4 策略表与几何探索回退、§B7 停止判据、PROJECT_INTENT.md §3 与 §7
**Confidence**: 5 — 对照所提供的完整接口与信息隔离说明

材料规定 Task-only 不接收远处语义记忆，又允许模型选择合法对象或观察点 ID，并在未命中时进入几何探索；没有定义无记忆组从何获得可选观察点、如何表达尚未建档的当前可见对象。已明确禁止泄漏真值对象表，但仅有禁止条款不足以形成可执行策略。实现者可能无意中提供真值命名候选，也可能让该组缺少其他组可用的探索能力，改变“先验记忆可用范围”这一对照含义。这里报告的是尚未排除的实现歧义，没有证据证明泄漏已发生。

最小修订是在现有范围内增加动作—输入来源表：无语义名称的观察点仅由共享几何地图生成，当前图像区域绑定 observation ID 和时间戳，语义对象 ID 仅来自该策略已经可见的记忆或当前观察；明确何时重新观察、何时由模型请求停止。三策略共用几何探索与接地规则，无需增加自动语义建图。验收用两个小案例：目标初始不可见时，Task-only 能在不读取对象表的条件下跨房间搜索；同一图像区域输入在三策略下经过同一接地路径，日志可追溯合法动作的来源。

### W2: 规则检索对照尚不能识别模型承担的语义决策

**Severity**: Major
**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md §B6，“另拟 20 次规则检索对照，以同一记忆和执行器检查 VLM 的额外作用。”
**Confidence**: 5 — 基于 §B4 的既有词法检索与 §B6 对照定义逐项比较

Selective-memory 的首版检索本身已经是标签、别名与属性/关系词法规则，因此再命名一个规则检索对照，并不说明到底替换了 VLM 的目标选择、消歧、探索还是视觉确认。仅改变检索器无法归因于模型语义作用；直接删去整个 VLM 又可能同时改变观察确认能力。核心选择性记忆研究仍可成立，但当前补充对照的解释需要明确。

最小修订是在现有 20 次预算内写明唯一被替换的决策环节及其输入输出。例如，以规则候选选择替换 VLM 对 JSON 候选的目标选择，保留共同的当前图像确认和导航执行，并将结论限定为该选择环节的增益。若作者希望研究完全无 VLM 的系统，应另行说明共同视觉前端与成本，不自动扩大本轮范围。验收要求同一条任务的成对决策轨迹能指出唯一变化的模块，并分别保留规则误选、模型误选和视觉确认失败；无需预设 VLM 必须胜出。

### W3: 三房间与前两候选可能使选择性输入退化为完整输入

**Severity**: Minor
**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md §B4，“默认前两个候选房间”；§B3，“Layout A：三房间受控场景”
**Confidence**: 5 — 由房间集合的直接关系推得，是否发生取决于具体检索结果

当当前房间和两个候选互异时，三房间场景会把全部房间对象重新纳入模型；此时策略名称不同，却可能没有实质记忆删减。这并不证明当前任务一定退化，也不应要求实验必然降低成本，但会影响对零收益的机制解释。

最小修订是在 pilot 记录每次注入的房间与对象数量、所选拓扑边、实际 tokens 和相对完整输入比例，并说明“必要连接”的确定性规则。连接可由所有候选与当前位置之间的共享几何图计算；不得先用隐藏正确实例选出唯一通路。正式配置据独立 pilot 冻结，不根据正式成功结果挑选有利案例。若仍有全量退化，保留这些任务并据实标识即可，无需强制扩大地图。

### W4: 可见目标判据还缺少可复核的量化边界

**Severity**: Minor
**Evidence Anchor**: text: docs/ENGINEERING_PLAN.md §B7，“当前相机能看到正确实例”
**Confidence**: 4 — 基于仿真可见性与对象目标导航评分的定义审查

独立核查实例、视野和遮挡的方向正确，但目前无法判断一个极小可见片段是否计为看到，或模型停止时使用的图像是否仍对应当前位姿。这属于可在 pilot 冻结的定义缺口，不能据此推断已有评分错误。

最小修订是给出图像时间对应规则和可见性计算方法，例如采用渲染实例掩码的可见像素面积或比例，并冻结阈值；该实例真值只供评分器。用完全遮挡、边缘微露和清晰可见三个场景检查判定，并确认模型接收的仍是普通 RGB。没有必要为此引入新的识别模型或额外主实验。

### W5: 历史 proposal 的 TACL 书目年份有误

**Severity**: Minor
**Evidence Anchor**: text: CSCI_5551_RoomMemory_Proposal.pdf，References [2]，“vol. 12, pp. 157–173, 2023”
**Confidence**: 5 — 已核对出版方索引中的年份、卷页和 DOI

该 DOI 对应 TACL 第 12 卷的 2024 年正式论文；2023 不能作为这条期刊引文的年份。此误差不否定长上下文位置敏感性的研究动机。保留原始 proposal，在纠错记录和后续报告中更正年份，并逐项核对引用格式即可。[ACL Anthology 正式记录](https://aclanthology.org/2024.tacl-1.9/)

### W6: 历史模型引用不能支持当前指定的两款模型

**Severity**: Minor
**Evidence Anchor**: text: CSCI_5551_RoomMemory_Proposal.pdf，References [12]，“Qwen3.5.”
**Confidence**: 5 — 引文条目与正文模型身份直接不一致，当前模型卡已核对

原 proposal 的正文将 Qwen3.6-35B-A3B 与 Qwen3.8-27B 指向 Qwen3.5 集合，无法作为两款具体模型的身份依据。当前工程计划和白名单已给出对应卡片及 checkpoint 身份要求，因此这是历史引用维护问题，不应重新开启已废弃的模型方案。保留原 PDF，在后续报告分别引用两款官方卡，并记录实际 revision、量化和运行身份；验证引用链接与运行 manifest 中的基座名称一一对应即可。[Qwen3.6-35B-A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B)、[Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B)

外部核验限于上述直接使用的原论文、出版记录和官方模型卡；未独立检查原 MemoryNavi 工作树，也未完成历史 proposal 全部数值引文的复核，因而不将其实现状态或历史性能计为本项目证据。本轮没有新增推荐作品，现有引文的核正依据已随相应发现给出。

### Suggested References

~~~yaml
[]
~~~

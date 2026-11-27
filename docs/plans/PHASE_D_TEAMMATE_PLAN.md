# Phase D 队友任务单

**现在请完成 4 项 pilot 图像盲评，将标签推回 `work/phase-d-teammate`。** 打开[匿名评图页](../../evaluation/phase_d/review-pilot/README.md)，即可逐项对照原图。拉取分支后也可离线打开各编号目录里的 JPEG，任务原文和可选参考名在 [tasks.json](../../evaluation/phase_d/review-pilot/tasks.json)。本项只需图片和 CSV 编辑器。

## D02　初审和回传

1. 按匿名编号独立比较确认图和目标参考图。任务文字包含距离要求。这份表只填写**可见目标的身份**，距离、接触、停稳与预算由 Spark 独立评分器处理。
2. 打开 [labels.csv](../../evaluation/phase_d/review-pilot/labels.csv)。保留表头和原来的四个 `item`。在 `reviewer` 填自己的署名或固定代号，在 `verdict` 选择下表的一个值。可在 `note` 简述可见特征。
3. 四项初审填完后提交这一个 CSV。初审为 `uncertain` 时，可先推回并标明待复核。另一名成员独立评图后，在原行填 `second_reviewer` 和 `second_verdict`（`visible_correct`、`wrong_target` 或 `unverifiable`）。复核认出目标时也填 `second_reference`。两位评审使用各自的代号。

| 初审 `verdict` | 何时使用 | `reference` |
|---|---|---|
| `visible_correct` | 从确认图中能辨认任务所指的目标实例 | 填本题的参考名，例如 `reference_1`，省略扩展名 |
| `wrong_target` | 能判断确认图未呈现正确目标，或呈现了错误实例 | 留空 |
| `uncertain` | 遮挡、局部特写或细节不足，无法可靠判断 | 留空，交另一人复核 |

在仓库根目录执行。若已经切到此分支，直接打开评图页即可。

```bash
git fetch origin
git switch work/phase-d-teammate
git pull --ff-only
```

填写后用以下命令回传标签。

```bash
git add -- evaluation/phase_d/review-pilot/labels.csv
git commit -m "Record human visibility review for Phase D pilot"
git push origin work/phase-d-teammate
```

本方从该分支取回 CSV，按匿名编号导入冻结批次。所需复核齐全且 `comparison_ready=true` 后，本方启动 60 项对照。

## D01　核查 agent 输入与原生动作

初审提交后可并行完成这项。使用此前 **Phase C 开发任务 T01** 的[真实请求和响应摘录](../../evaluation/phase_d/development-t01/request-excerpts.json)，另附三张请求中实际发送的前视图：[无记忆](../../evaluation/phase_d/development-t01/task_only.jpg)、[全量](../../evaluation/phase_d/development-t01/complete.jpg)、[选择性](../../evaluation/phase_d/development-t01/selective.jpg)。

核查每行的授权房间、对象 ID、当前图像和首个原生调用。在使用对象 ID 的调用中，对照当前授权表；在无记忆组中检查查询能否获得远端对象先验。再核对三组导航 seed 和 `finish_reviews`，该数组列出计入总请求的身份复核。摘录覆盖首轮输入、首个调用及返回摘要，并列出复核请求。还可对照[开发复测记录](../PHASE3_AGENT_RETEST_2026-11-26.md)。可将三组各一句核查结论附在本节，按实际发现注明策略、请求号和工具。此项与 pilot 四行标签分别提交。

## 正式对照之后

- **D03**　本方跑完 60 项后，会提供该批自己的匿名确认帧与标签表。按同一规则初审，疑难项交另一位成员。
- **D04–D05**　评分结束后，本方提供可对齐的 run ID、轨迹与评分。队友从有代表性的运行中摘出任务提示、获准记忆、关键原生调用和终态，解释成功与失败各一例。实际结果缺少某类时如实说明。上述材料供两人合写报告和展示。[Phase D 总计划](PHASE_D_PLAN.md)

# 单模型正式实验操作说明

在已安装公寓 RGB-D 快照的工作区运行。宿主使用锁定的 Python 环境，仿真使用独占的 evaluation bridge 和原生 Nav2。组员评图时只取匿名包。

## 冻结与批跑

本轮采用 `phase2_spark_formal_v1`，快照 `0ccffe17f2f1a08721e3`，本机 Qwen3.6-35B-A3B NVFP4。模型和 ROS 独占串行运行，每项开始前完整复位。区组内三策略共享同一任务和重复派生的采样 seed，每次运行独立分配 cache_salt。运行目录记录源码提交、配置、预存矩阵、每次启动记录及原始请求。

```bash
OUT=results/phase2_pilot_20261121/formal_v1
.venv/bin/python -m evaluation.phase2_batch run --phase pilot --container csci5551-phase2-pilot --output "$OUT"
.venv/bin/python -m evaluation.phase2_batch review --phase pilot --output "$OUT"
```

使用相同冻结版本和输出目录续跑。已运行的失败保留为终态。若控制进程被强行终止，先核对进程、机器人停止状态和事件文件，归档中断事实，再处理受影响区组。

## 人工可见性和共享预算

将 `review-pilot` 目录独立交一名成员。按匿名编号看任务、参考图和确认图，填写 `labels.csv`；疑难项交另一人复核。研究成功取独立评分。所有 12 条在线耗时均进入线性 P90。计算 `1.25 × P90`，向上取整为 30 秒倍数，截断到 120–360 秒，写入 `budget.json`。

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase pilot --output "$OUT" --labels "$OUT/review-pilot/labels.csv"
.venv/bin/python -m evaluation.phase2_batch run --phase comparison --container csci5551-phase2-pilot --output "$OUT"
.venv/bin/python -m evaluation.phase2_batch review --phase comparison --output "$OUT"
.venv/bin/python -m evaluation.phase2_batch grade --phase comparison --output "$OUT" --labels "$OUT/review-comparison/labels.csv"
.venv/bin/python -m evaluation.phase2_analysis "$OUT/comparison.csv"
```

复核时使用原审图包的匿名编号。自动条件失败的样本也保留。请求超时或在途取消造成 usage 缺失时只累计已知 tokens 并标记完整性。六十项按十个任务聚类，共同成功的全量／选择性配对另计累计成本差。T01/T02 使用过开发反馈，披露这两项并另列 T03–T10 的结果。离线采集时间见[快照成本](OFFLINE_MEMORY_COST.md)。

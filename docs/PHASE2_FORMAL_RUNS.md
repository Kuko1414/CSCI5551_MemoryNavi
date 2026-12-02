# 单模型配对实验与历史结果重算

在 Spark 上完成环境安装、完整快照加载及 `make bootstrap` 后，用 `make evaluation` 启动评价 bridge 和 Nav2。普通演示入口为 `make up`，同一工作树切换模式先执行 `make stop`。默认容器 `csci5551-course-slim`、ROS 域 69、Webots 端口 1251。可复用完整批次命令。[批跑与离线重算](../evaluation/PHASE2_BATCH.md)

新建批次默认采用 [v2 配置](../configs/phase2_spark_nothink_v2.json)，导航关闭 thinking，每项最多 50 次请求。续跑沿用已经记录的批次配置；旧 Phase D v1 开启导航 thinking、每项 40 次。

1. 课程版从干净提交开新批次，例如 `BATCH=results/course-batch/v1`。用 `evaluation.phase2_batch run --phase pilot` 串行执行 P01–P04 × 三策略，每次复位、独立停车并归档。
2. 用 `review` 导出匿名图包，初审只看公开任务、候选参考和确认帧。疑难交另一位评审复核。本方用 `grade` 导入签名的标签表。12 项真实耗时（含失败）确定共同预算，`budget.json` 的 `comparison_ready=true` 后启动对照。
3. 按预存顺序跑 T01–T10 × 两次重复 × 三策略，在 60 次全部结束后生成正式对照专用的匿名图包。每个回合以独立评分为准，保留超时、碰撞、主动未完成和不完整的请求用量。
4. 回填全部正式标签后，运行 `.venv/bin/python -m evaluation.phase2_analysis "$BATCH/comparison.csv"`。结果包含三策略成功率、整体成本、共同成功配对差异和有效样本数。T01、T02 有开发曝光，另报 T03–T10。[离线记忆成本](OFFLINE_MEMORY_COST.md)

归档 Phase D v1 的实际运行提交是 `8c34d1f`，工作树内保存的原批次在 `results/phase_d_8c34d1f/v1/`。用原批次的副本做重算，保留目录关系、终态、遥测、已回传标签和匿名映射。离线 `summarize`、`grade`、`phase2_analysis` 均可在宿主执行。新版本的物理运行使用新的结果目录和源码提交。

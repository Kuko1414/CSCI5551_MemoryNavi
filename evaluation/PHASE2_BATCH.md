# Matched navigation experiment on Spark

The experiment uses one apartment snapshot, one Qwen model and three memory policies. Four pilot tasks calibrate a common online budget. Ten comparison tasks with two repeats per policy produce 60 scored slots. The batch records the code commit, snapshot, world, task matrix and model profile so another run can use the same inputs.

## Run a fresh batch

Install the RGB-D release and complete bootstrap in the same checkout. Stop any running demo from that checkout with `make stop`, then use the evaluation bridge to restore episodes and record hidden truth. Use a clean, committed runtime tree and a fresh batch directory under `results/`. A persistent terminal such as tmux is convenient for the serial run. [Spark setup](../README.md)

```bash
make evaluation
make status
BATCH=results/course-batch/v1
.venv/bin/python -m evaluation.phase2_batch run --phase pilot --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch review --phase pilot --output "$BATCH"
```

The operator gives the reviewer `review-pilot/`, which contains anonymous IDs, the public instructions, target references, confirmation images and a blank CSV. The operator keeps the key, raw requests and telemetry. One reviewer records each verdict and a reference for `visible_correct`. A different reviewer resolves uncertain cases. Enter the completed form at the path passed to `--labels` before grading.

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase pilot \
  --output "$BATCH" --labels "$BATCH/review-pilot/labels.csv"
.venv/bin/python -m evaluation.phase2_batch run --phase comparison --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch review --phase comparison --output "$BATCH"
```

Comparison requires 12 measured pilot terminals, independent stops and resolved grades. The online cap uses all 12 measurements, including failures. Multiply the linear 90th percentile by 1.25, round up to a multiple of 30 seconds and bound the result to 120–360 seconds. The three policies use the same seed within each task and repeat, with a separate cache salt per run. New batches default to navigation thinking off and at most 50 model requests per episode. `--profile` selects an explicit profile; resuming without it reads the profile already recorded in that batch. [New batch profile](../configs/phase2_spark_nothink_v2.json) · [Phase D v1 profile](../configs/phase2_spark_formal_v1.json)

After the comparison review, import the returned labels and generate the analysis:

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase comparison \
  --output "$BATCH" --labels "$BATCH/review-comparison/labels.csv"
.venv/bin/python -m evaluation.phase2_analysis "$BATCH/comparison.csv"
make stop
```

Re-enter the same run command on the original commit and batch directory to resume. Finished failures remain in their slots. For a missing terminal after interruption, reconcile the original episode, recorder and stop before continuing.

## Recompute archived results

Phase D v1 ran on `8c34d1f` in `results/phase_d_8c34d1f/v1/` of its separate worktree. Keep the archive as collected. To regenerate CSVs or apply returned labels, make a working copy of the complete batch, preserving its relative directories, protocol, trial reports, telemetry and private review keys. Set `BATCH` to the copy. Summarizing, grading and analysis run on the host and can be done with the robot and model offline.

```bash
.venv/bin/python -m evaluation.phase2_batch summarize --phase pilot --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch summarize --phase comparison --output "$BATCH"
```

Use the matching original reviewer form for the `grade` command above. Blank items remain pending. For 60 independently scored slots, `phase2_analysis` writes `comparison_analysis/summary.md`, `paired.csv` and `analysis.json`. It reports all outcomes and separately measures cost differences on jointly successful pairs. Token means use runs with complete usage.

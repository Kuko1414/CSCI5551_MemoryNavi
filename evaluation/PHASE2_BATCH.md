# Formal Spark batch

The batch reads the checked-in 72-slot schedule and uses the same native runner as the development trials. Run it on the Spark from the repository root after the evaluation bridge and Nav2 are ready. Use a dedicated container that mounts this checkout at `/project` and reserve the local Qwen service for this batch. Set the two shell variables below to the batch directory and the prepared container name.

```bash
BATCH=results/phase2_pilot_20261121/formal_v1
ROBOT=csci5551-phase2-pilot
.venv/bin/python -m evaluation.phase2_batch run --phase pilot --output "$BATCH" --container "$ROBOT"
.venv/bin/python -m evaluation.phase2_batch summarize --phase pilot --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch review --phase pilot --output "$BATCH"
```

The first run freezes the source commit, snapshot, world, profile, tasks, answers and schedule. Each attempt records its seed, unique cache salt and limits. Run the batch under a persistent operator shell such as tmux. Re-entering the same command skips finished attempts, including navigation, budget and API failures. A failed preflight can be attempted again in a fresh attempt directory. A missing terminal report or an unconfirmed independent stop requires checking the worker and robot before another episode. Keep the original artifacts whenever an infrastructure interruption requires a revised batch.

Give the human reviewer **only the `review-pilot/` directory**. It contains task instructions, references and anonymized confirmation frames for eligible runs. Keep the mapping, telemetry and costs with the independent evaluator. The first reviewer fills in `labels.csv`; a different second reviewer resolves uncertain items. Blank rows remain pending. Apply the returned form and read the resulting budget and scores:

```bash
.venv/bin/python -m evaluation.phase2_batch grade --phase pilot --output "$BATCH" --labels "$BATCH/review-pilot/labels.csv"
```

`pilot.csv` distinguishes agent completion from independent success and records requests, returned usage, wall/online time, navigation/recovery attempts, path, contacts and peak sampled whole-host memory. All twelve measured online times enter `budget.json`, including failed runs. Comparison becomes available once the pilot has twelve terminal records, confirmed cleanup stops and resolved independent grades. The primary verdict remains pending while a candidate is awaiting a human label.

```bash
.venv/bin/python -m evaluation.phase2_batch run --phase comparison --output "$BATCH" --container "$ROBOT"
.venv/bin/python -m evaluation.phase2_batch review --phase comparison --output "$BATCH"
.venv/bin/python -m evaluation.phase2_batch grade --phase comparison --output "$BATCH" --labels "$BATCH/review-comparison/labels.csv"
.venv/bin/python -m evaluation.phase2_analysis "$BATCH/comparison.csv"
```

The final table contains 60 matched slots. `comparison_analysis/` contains the per-policy summaries and common-success pairs. The experiment uses one Qwen base model, three memory policies, and identical start conditions within each task/repeat block.

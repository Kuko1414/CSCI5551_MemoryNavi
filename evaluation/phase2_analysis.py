"""Analyze the scored, matched 60-run single-model comparison."""
import argparse
import csv
import json
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import mean, median

import numpy as np

POLICIES = ('task_only', 'complete', 'selective')
TASKS = tuple(f'T{i:02}' for i in range(1, 11))
SUBSETS = {'all': TASKS, 'development_tasks': TASKS[:2], 'other_eight': TASKS[2:]}
METRICS = ('online_seconds', 'wall_seconds', 'path_length_m', 'model_requests',
           'navigation_attempts', 'recover_navigation_calls', 'host_memory_peak_bytes',
           'input_tokens_returned', 'output_tokens_returned')
TOKEN_METRICS = ('input_tokens_returned', 'output_tokens_returned')


def read_comparison(path):
    with Path(path).open(newline='', encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    expected = set(product(TASKS, (0, 1), POLICIES))
    keyed = {}
    for row in rows:
        key = (row['task'], int(row['repeat']), row['policy'])
        if key in keyed or key not in expected:
            raise ValueError(f'unexpected or duplicate comparison slot {key}')
        if row['slot_state'] != 'finished' or row['independent_success'] not in ('True', 'False'):
            raise ValueError(f'{key} still needs execution or independent scoring')
        row['success'] = row['independent_success'] == 'True'
        row['has_usage'] = row['usage_complete'] == 'True'
        for field in METRICS:
            row[field] = float(row[field]) if row[field] else None
        keyed[key] = row
    if expected != set(keyed):
        raise ValueError(f'missing {len(expected - set(keyed))} comparison slots')
    if len({row['model'] for row in rows}) != 1:
        raise ValueError('comparison requires one model profile')
    return keyed


def metric_value(row, key):
    if key in TOKEN_METRICS and not row['has_usage']:
        return None
    return row[key]


def describe(values):
    measured = [value for value in values if value is not None]
    return {'n': len(measured), 'mean': mean(measured) if measured else None,
            'median': median(measured) if measured else None}


def analyze(keyed):
    subsets = {}
    paired = []
    for subset, tasks in SUBSETS.items():
        policy_data = {}
        for policy in POLICIES:
            rows = [keyed[t, r, policy] for t in tasks for r in (0, 1)]
            successes = sum(row['success'] for row in rows)
            policy_data[policy] = dict(
                n=len(rows), successes=successes, success_rate=successes / len(rows),
                meets_16_of_20=(successes >= 16) if subset == 'all' else None,
                n_complete_usage=sum(row['has_usage'] for row in rows),
                failures_by_reason=dict(Counter(row['score_reason'] for row in rows if not row['success'])),
                termination_reasons=dict(Counter(row['termination_reason'] for row in rows)),
                metrics={m: describe(metric_value(row, m) for row in rows) for m in METRICS})

        # Each draw selects whole tasks, retaining the two repeats and both policies together.
        differences = np.array([mean(int(keyed[t, r, 'selective']['success']) -
                                     int(keyed[t, r, 'complete']['success']) for r in (0, 1))
                                for t in tasks])
        ci = None
        if subset == 'all':
            draws = np.random.default_rng(5551).choice(differences, size=(10000, len(tasks)), replace=True)
            ci = np.quantile(draws.mean(axis=1), [.025, .975]).tolist()

        pair_rows = []
        for t, repeat in product(tasks, (0, 1)):
            complete, selective = (keyed[t, repeat, policy] for policy in ('complete', 'selective'))
            pair = dict(task=t, repeat=repeat, complete_run_id=complete['run_id'],
                        selective_run_id=selective['run_id'], complete_success=complete['success'],
                        selective_success=selective['success'],
                        jointly_successful=complete['success'] and selective['success'])
            for m in METRICS:
                c, s = metric_value(complete, m), metric_value(selective, m)
                pair['delta_' + m] = s - c if pair['jointly_successful'] and c is not None and s is not None else None
            pair_rows.append(pair)
        if subset == 'all':
            paired = pair_rows
        subsets[subset] = dict(tasks=tasks, by_policy=policy_data,
                               success_rate_delta=float(differences.mean()), success_rate_delta_ci95=ci,
                               n_jointly_successful=sum(pair['jointly_successful'] for pair in pair_rows),
                               jointly_successful_deltas={m: describe(pair['delta_'+m] for pair in pair_rows) for m in METRICS})
    return subsets, paired


def formatted(value, digits=2):
    return 'NA' if value is None else f'{value:.{digits}f}'


def write_analysis(source, output):
    keyed = read_comparison(source)
    subsets, pairs = analyze(keyed)
    output.mkdir(parents=True, exist_ok=True)
    with (output/'paired.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)
    protocol = dict(model=next(iter(keyed.values()))['model'], source_csv=str(source),
                    difference='selective minus complete', bootstrap_unit='task, with both paired repeats',
                    bootstrap_resamples=10000, bootstrap_seed=5551, subsets=subsets)
    (output/'analysis.json').write_text(json.dumps(protocol, indent=2, allow_nan=False)+'\n')
    lines = ['# 单模型三策略配对结果', '',
             '按独立评分汇总。在线时间包括成功、超时、取消和 API 失败。',
             'token 均值只使用 usage 完整的运行，样本数单列。整机内存使用记录期间的采样峰值。',
             '', '| 任务组 | 策略 | 成功 / 次数 | 平均在线秒 | 平均路径 m | 平均请求数 | 平均输入 tokens | 完整 usage 数 |',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    labels = {'all': 'T01–T10', 'development_tasks': 'T01–T02（已开发）', 'other_eight': 'T03–T10'}
    for name, data in subsets.items():
        for policy, row in data['by_policy'].items():
            metrics = row['metrics']
            vals = [formatted(metrics[key]['mean']) for key in ('online_seconds', 'path_length_m', 'model_requests')]
            lines.append(f"| {labels[name]} | {policy} | {row['successes']} / {row['n']} | " +
                         ' | '.join(vals) + f" | {formatted(metrics['input_tokens_returned']['mean'], 0)} | {row['n_complete_usage']} |")
    all_rows = subsets['all']
    lo, hi = all_rows['success_rate_delta_ci95']
    lines += ['', f"选择性减全量的成功率差为 {100*all_rows['success_rate_delta']:.1f} 个百分点。"
                 f"按 10 个任务整簇重采样 10,000 次的 95% 百分位区间为 [{100*lo:.1f}, {100*hi:.1f}] 个百分点。",
              '', f"20 个任务／重复配对中共有 {all_rows['n_jointly_successful']} 对两策略均成功。", '',
              '| 共同成功配对中的差值（选择性减全量） | 可计算对数 | 中位差 |', '|---|---:|---:|']
    for m in ('online_seconds','wall_seconds','path_length_m','model_requests','input_tokens_returned','output_tokens_returned'):
        d = all_rows['jointly_successful_deltas'][m]
        lines.append(f"| {m} | {d['n']} | {formatted(d['median'])} |")
    lines += ['', '逐对结果见 [paired.csv](paired.csv)，逐策略失败原因、动作、资源和完整计量样本数见 [analysis.json](analysis.json)。']
    (output/'summary.md').write_text('\n'.join(lines)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('comparison_csv', type=Path, help='comparison.csv from phase2_batch summarize/grade')
    parser.add_argument('--output', type=Path, help='default: sibling comparison_analysis directory')
    args = parser.parse_args()
    write_analysis(args.comparison_csv, args.output or args.comparison_csv.parent/'comparison_analysis')


if __name__ == '__main__':
    main()

"""Shared online budget from all twelve single-model pilot runs."""
import math


def freeze_single_model_budget(records):
    if len(records) != 12:
        raise ValueError('pilot_requires_12_records')
    models = {row['model'] for row in records}
    tasks = {row['task'] for row in records}
    slots = {(row['policy'], row['task']) for row in records}
    expected = {(policy, task) for policy in ('task_only','complete','selective') for task in tasks}
    if len(models) != 1 or len(tasks) != 4 or slots != expected:
        raise ValueError('pilot_matrix_incomplete')
    times = sorted(float(row['online_seconds']) for row in records)
    if any(not math.isfinite(t) or t < 0 for t in times):
        raise ValueError('invalid_pilot_cost')
    position = .9 * (len(times) - 1)
    low, high = math.floor(position), math.ceil(position)
    p90 = times[low] + (times[high] - times[low]) * (position - low)
    verdicts = [row['independent_success'] for row in records]
    return dict(
        scope='single_model_phase2', pool_size=len(times), percentile='linear pooled P90; failures included',
        p90_seconds=p90, budget_seconds=min(360, max(120, 30 * math.ceil(1.25 * p90 / 30))),
        pilot_not_completed_count=sum(row['status'] not in ('completed', 'stopped') for row in records),
        pilot_failed_count=sum(v is False for v in verdicts),
        pilot_pending_review=sum(v is None for v in verdicts),
        pilot_success_count=sum(v is True for v in verdicts),
        failure_count_basis='independent_score',
    )

import json
from pathlib import Path
import pytest
from evaluation.matrix_v2 import build_matrix
from evaluation.budget import freeze_single_model_budget

ROOT=Path(__file__).resolve().parents[1]


def test_task_matrix_preserves_matched_starts_and_hides_answers():
    tasks=json.loads((ROOT/'evaluation/phase2/tasks.json').read_text())
    assert all('target_id' not in t and 'acceptable_target_ids' not in t for t in tasks['tasks'])
    matrix=build_matrix(tasks)
    assert len(matrix['rows'])==72 and not matrix['execution_ready']
    assert sum(r['split']=='pilot' for r in matrix['rows'])==12
    for task in tasks['tasks']:
        for repeat in range(1 if task['split']=='pilot' else 2):
            rows=[r for r in matrix['rows'] if r['task_id']==task['id'] and r['repeat']==repeat]
            assert len(rows)==3 and {r['policy'] for r in rows}=={'task_only','complete','selective'}
            assert all(r['start']==task['start'] for r in rows)


def test_single_model_budget_keeps_failed_samples():
    rows=[dict(model='m',policy=p,task=t,online_seconds=100.,status='completed',independent_success=True)
          for p in ('task_only','complete','selective') for t in range(4)]
    result=freeze_single_model_budget(rows)
    assert result['pool_size']==12 and result['budget_seconds']==150 and result['pilot_failed_count']==0
    rows[-1].update(online_seconds=600.,status='budget_exhausted',independent_success=False)
    assert freeze_single_model_budget(rows)['pilot_failed_count']==1
    with pytest.raises(ValueError):freeze_single_model_budget(rows[:-1])

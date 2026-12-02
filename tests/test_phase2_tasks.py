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


@pytest.mark.parametrize('use_legacy', [False, True], ids=['new-v2', 'explicit-v1'])
def test_new_batch_and_resume_use_the_selected_decoding_profile(tmp_path, monkeypatch, use_legacy):
    from argparse import Namespace
    from evaluation import phase2_batch
    from evaluation.contracts import RunLimits
    from evaluation.request_profile import formal_request_profile

    # Protocol freezing requires a clean checkout; the inputs come from the real checked-in files.
    def clean_git(command, **kwargs):
        return {'status': '', 'rev-parse': 'fixture-sha\n'}[command[1]]

    monkeypatch.setattr(phase2_batch.subprocess, 'check_output', clean_git)
    legacy = ROOT / 'configs/phase2_spark_formal_v1.json'
    source = legacy if use_legacy else phase2_batch.DEFAULT_PROFILE
    expected_cap = 40 if use_legacy else 50
    _, _, profile = phase2_batch.freeze_protocol(tmp_path, Namespace(profile=legacy if use_legacy else None))
    assert RunLimits().max_requests == 50
    assert profile['pilot_limits']['max_requests'] == profile['comparison_limits']['max_requests'] == expected_cap
    saved = tmp_path / 'profile.json'
    assert saved.read_bytes() == source.read_bytes()

    # Resuming without --profile must keep an explicitly frozen v1 profile as well.
    assert phase2_batch.freeze_protocol(tmp_path, Namespace(profile=None))[2] == profile
    monkeypatch.setenv('ROOM_MEMORY_PHASE2_PROFILE', str(saved))
    monkeypatch.setenv('ROOM_MEMORY_TRIAL_SEED', '5551')
    monkeypatch.setenv('ROOM_MEMORY_CACHE_SALT', 'test-run')
    wire = formal_request_profile('selective', profile['snapshot_id'], profile['served_model'], profile['endpoint'])
    assert wire['extra_body']['chat_template_kwargs']['enable_thinking'] is use_legacy

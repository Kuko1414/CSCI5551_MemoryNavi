import time
from pathlib import Path
from evaluation.supervisor import supervise
from evaluation.contracts import RunLimits

MOCK=str(Path(__file__).parent/'fixtures/research_mock_backend.py')


def test_process_watchdog_stops_even_a_blocked_event_loop(tmp_path):
    stopped=[];start=time.monotonic()
    result=supervise(MOCK,'block',{'run_id':'blocked','policy':'task_only','snapshot_id':'s'},
                     RunLimits(40,10,.1),tmp_path/'blocked',lambda:stopped.append(True) or {'status':'stopped'},'mock')
    assert result['status']=='budget_exhausted' and stopped==[True]
    assert time.monotonic()-start<4.


def test_mock_is_explicit_and_cleanup_cannot_overwrite_outcome(tmp_path):
    result=supervise(MOCK,'finish',{'run_id':'ok','policy':'complete','snapshot_id':'s'},
                     RunLimits(40,10,10),tmp_path/'ok',lambda:{'status':'stopped'},'mock')
    assert result['mode']=='mock' and result['status']=='completed'
    assert result['model_requests']==1 and result['usage_complete']
    assert (tmp_path/'ok/agent/events.jsonl').exists()

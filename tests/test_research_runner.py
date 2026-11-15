import asyncio,json
from types import SimpleNamespace as S
import pytest
from evaluation.contracts import RunLimits,REQUIRED_CAPABILITIES,normalize_result,check_backend
from evaluation.runner import BudgetMeter,BudgetExceeded,ContractError,run_agent_episode
from evaluation.scoring_v2 import score_episode


def test_motion_union_and_active_request_budget():
    now=[0.];meter=BudgetMeter(RunLimits(2,100,10),clock=lambda:now[0])
    now[0]=1;meter.event({'event':'model_request_started'})
    now[0]=3;meter.event({'event':'phase_start','phase':'motion','operation_id':'m'})
    now[0]=13;meter.event({'event':'phase_start','phase':'settling','operation_id':'s'})
    now[0]=14;meter.event({'event':'phase_end','operation_id':'m','execution_seconds':11})
    now[0]=15;meter.event({'event':'phase_end','operation_id':'s','execution_seconds':2})
    assert meter.times()==(15,3)
    meter.event({'event':'model_request_started'})
    with pytest.raises(BudgetExceeded,match='request'):meter.event({'event':'model_request_started'})
    now[0]=22
    with pytest.raises(BudgetExceeded,match='online'):meter.check()


def test_completion_and_scope_cannot_be_guessed_from_prose():
    context={'run_id':'r','policy':'task_only','snapshot_id':'s'}
    assert normalize_result('done',context)['status']=='failed'
    assert normalize_result({'status':'completed'},context)['status']=='failed'
    assert normalize_result({'status':'completed','requested_finish':'false','confirmation_image_id':'image'},context)['status']=='failed'
    assert normalize_result({'policy':'complete','status':'incomplete'},context)['termination_reason']=='contract_scope_mismatch'


def test_budget_exit_preserves_failure_and_cleanup(tmp_path):
    async def backend(task,*,policy,snapshot_id,run_id,limits,event_sink,session_id,artifact_dir):
        event_sink({'event':'model_request_started'});await asyncio.sleep(1)
    mod=S(arun_task=backend,RESEARCH_CAPABILITIES=REQUIRED_CAPABILITIES,EXECUTION_KIND='mock')
    calls=[]
    async def stop():calls.append(1);return {'status':'stopped'}
    result=asyncio.run(run_agent_episode(mod,'task',{'run_id':'r','policy':'selective','snapshot_id':'s'},
                                        RunLimits(40,2,.05),tmp_path/'run',stop,'mock'))
    assert result['status']=='budget_exhausted' and not result['requested_finish'] and calls==[1]
    assert result['model_requests']==1 and not result['usage_complete']


def test_missing_backend_capabilities_never_start_an_episode(tmp_path):
    async def legacy(task):raise AssertionError('must not execute')
    async def stop():raise AssertionError('must not touch robot before preflight')
    result=asyncio.run(run_agent_episode(S(arun_task=legacy),'task',{},RunLimits(),tmp_path/'run',stop))
    assert result['status']=='not_started' and not result['execution_started']


def terminal():
    r={'status':'completed','requested_finish':True,'capture_session_id':'s','episode':2,
       'confirmation_image_id':'image','stop_observation_id':11,'last_motion_end_sim_time':4.}
    rows=[{'capture_session_id':'s','episode':2,'image_id':'image' if i==10 else 'stop',
           'observation_id':i,'sim_time':float(i),'pose':[1.,0.,0.],'speed':0.,'angular_speed':0.,
           'contact_count':0,'path_length_m':3.,'objects':{'a':{'aabb':[[-.5,-.5,0],[.5,.5,1]]},
                                                        'b':{'aabb':[[4,4,0],[5,5,1]]}}} for i in (10,11)]
    return r,rows


def test_live_scoring_requires_correct_reviewed_target_and_fresh_frame():
    r,rows=terminal()
    assert score_episode(r,rows,['a'])['reason']=='pending_visibility_review'
    review={'image_id':'image','object_id':'a','status':'visible_correct'}
    assert score_episode(r,rows,['a'],review)['success']
    assert not score_episode(r,rows,['b'],review)['success']
    assert not score_episode({**r,'requested_finish':False},rows,['a'],review)['success']
    assert not score_episode({**r,'last_motion_end_sim_time':10.5},rows,['a'],review)['success']
    rows[-1]['angular_speed']=.2
    assert score_episode(r,rows,['a'],review)['reason']=='motion_after_confirmation'


def test_mock_and_cross_episode_data_never_count_as_success():
    r,rows=terminal();review={'image_id':'image','object_id':'a','status':'visible_correct'}
    assert not score_episode({**r,'mode':'mock'},rows,['a'],review)['success']
    assert not score_episode({**r,'episode':3},rows,['a'],review)['score_available']


def test_limits_and_motion_measurements_reject_nonfinite_values():
    for limits in [(0,10,10),(1,float('inf'),10),(1,10,float('nan')),(True,10,10)]:
        with pytest.raises(ValueError):RunLimits(*limits)
    now=[0.];meter=BudgetMeter(RunLimits(),clock=lambda:now[0])
    meter.event({'event':'phase_start','phase':'motion','operation_id':'move'})
    now[0]=1.
    with pytest.raises(ContractError,match='invalid_execution_duration'):
        meter.event({'event':'phase_end','operation_id':'move','execution_seconds':float('nan')})


def test_contact_budget_missing_frame_and_unverifiable_review_cannot_pass():
    r,rows=terminal();review={'image_id':'image','object_id':'a','status':'visible_correct'}
    assert not score_episode({**r,'status':'budget_exhausted'},rows,['a'],review)['success']
    assert not score_episode({**r,'confirmation_image_id':'missing'},rows,['a'],review)['score_available']
    assert not score_episode(r,rows,['a'],{**review,'status':'unverifiable'})['success']
    rows[-1]['contact_count']=1
    assert score_episode(r,rows,['a'],review)['reason']=='contact'

"""B5 handoff contracts. Capability declarations do not replace integration tests."""
from dataclasses import dataclass,asdict
import inspect
import math

REQUIRED_CAPABILITIES=frozenset({'policy_scope','snapshot_pin','bounded_image_history','structured_terminal',
                                'phase_events','model_usage','cooperative_cancellation'})
REQUIRED_ARGUMENTS=frozenset({'policy','snapshot_id','run_id','session_id','limits','event_sink','artifact_dir'})


@dataclass(frozen=True)
class RunLimits:
    max_requests:int=50
    wall_seconds:float=1200.
    online_seconds:float=720.
    def __post_init__(self):
        if isinstance(self.max_requests,bool) or not isinstance(self.max_requests,int) or self.max_requests<=0:
            raise ValueError('max_requests_must_be_positive_integer')
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0
               for v in (self.wall_seconds,self.online_seconds)):
            raise ValueError('time_limits_must_be_finite_and_positive')
    def to_dict(self):return asdict(self)


def check_backend(module, expected_model='Qwen/Qwen3.6-35B-A3B'):
    fn=getattr(module,'arun_task',None)
    params=set(inspect.signature(fn).parameters) if callable(fn) else set()
    declared=set(getattr(module,'RESEARCH_CAPABILITIES',()))
    missing=sorted(REQUIRED_CAPABILITIES-declared)
    args=sorted(REQUIRED_ARGUMENTS-params)
    kind=getattr(module,'EXECUTION_KIND','undeclared')
    model=getattr(module,'MODEL_BASE_ID',None)
    model_ok=kind=='mock' or model==expected_model
    ready=inspect.iscoroutinefunction(fn) and not missing and not args and model_ok and kind in ('mock','real')
    return {'ready':ready,'missing_capabilities':missing,
            'missing_arguments':args,
            'execution_kind':kind,'model_base_id':model,'single_model_profile_verified':model_ok,
            'reason':None if ready else 'agent_contract_not_ready'}


def normalize_result(raw,context):
    if not isinstance(raw,dict):return {**context,'status':'failed','termination_reason':'unstructured_agent_result','requested_finish':False}
    if any(key in raw and raw[key]!=value for key,value in context.items()):
        return {**context,'status':'failed','termination_reason':'contract_scope_mismatch','requested_finish':False}
    status=raw.get('status')
    if status not in ('completed','incomplete','failed','cancelled','budget_exhausted'):status='failed'
    result={**raw,**context,'status':status,'termination_reason':raw.get('termination_reason','unspecified')}
    if status=='completed' and (raw.get('requested_finish') is not True or not isinstance(raw.get('confirmation_image_id'),str) or not raw['confirmation_image_id']):
        result.update(status='failed',termination_reason='missing_finish_or_confirmation')
    return result

"""Budgeted, instrumented agent adapter. It never implements a memory policy."""
from __future__ import annotations
import asyncio,json,math,time
from pathlib import Path
from .contracts import RunLimits,normalize_result
from spatial_memory.frames import atomic_json


class BudgetExceeded(RuntimeError):pass
class ContractError(RuntimeError):pass
CLEANUP_GRACE_SECONDS=30.


def copy_terminal_measurements(result, terminal_result):
    """Keep the evaluator's verdict and attach the measurements frozen by its worker."""
    for key in ('mode', 'execution_started', 'wall_seconds', 'online_seconds',
                'model_requests', 'usage', 'usage_complete'):
        result[key] = terminal_result[key]


def union_duration(intervals):
    total=0.;end=None
    for a,b in sorted(intervals):
        if end is None or a>end:total+=b-a;end=b
        elif b>end:total+=b-end;end=b
    return total


class BudgetMeter:
    def __init__(self,limits,clock=time.monotonic):
        self.limits=limits;self.clock=clock;self.start=clock();self.requests=0;self.active={};self.closed=[]
    def times(self):
        now=self.clock();intervals=self.closed+[(a,now) for phase,a in self.active.values() if phase in ('motion','settling')]
        wall=now-self.start;return wall,max(0.,wall-union_duration(intervals))
    def check(self):
        wall,online=self.times()
        if wall>=self.limits.wall_seconds:raise BudgetExceeded('wall_time_limit')
        if online>=self.limits.online_seconds:raise BudgetExceeded('online_time_limit')
    def event(self,event):
        self.check();kind=event['event'];now=self.clock()
        if kind=='model_request_started':
            if any(p in ('motion','settling') for p,_ in self.active.values()):raise ContractError('model_request_during_motion')
            if self.requests>=self.limits.max_requests:raise BudgetExceeded('model_request_limit')
            self.requests+=1
        elif kind=='phase_start':
            op=event['operation_id'];phase=event['phase']
            if op in self.active:raise ContractError('duplicate_phase_start')
            if phase not in ('motion','settling') and any(p in ('motion','settling') for p,_ in self.active.values()):raise ContractError('online_phase_overlaps_motion')
            if phase in ('motion','settling') and any(p not in ('motion','settling') for p,_ in self.active.values()):raise ContractError('motion_overlaps_online_phase')
            self.active[op]=(phase,now)
        elif kind=='phase_end':
            value=self.active.pop(event['operation_id'],None)
            if value is None:raise ContractError('phase_end_without_start')
            phase,a=value
            if phase in ('motion','settling'):
                measured=event.get('execution_seconds',0.)
                if isinstance(measured,bool) or not isinstance(measured,(int,float)) or not math.isfinite(measured) or measured<0 or measured>now-a+.1:raise ContractError('invalid_execution_duration')
                self.closed.append((a,a+min(measured,now-a)))


async def run_agent_episode(module,instruction,context,limits,output,stop_callback,mode='research'):
    """The caller handles world reset and hidden truth recording separately."""
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    # The public run entry checks the full contract before any robot operation.
    # Direct workers also keep synthetic backends explicitly scoped to mock runs.
    if getattr(module, 'EXECUTION_KIND', None) != ('mock' if mode == 'mock' else 'real'):
        result = {**context, 'mode': mode, 'status': 'not_started', 'execution_started': False,
                  'termination_reason': 'agent_contract_not_ready'}
        atomic_json(output/'result.json', result)
        return result
    meter=BudgetMeter(limits);events=(output/'events.jsonl').open('w');usage=[];task=None;raw=None
    terminal=None
    atomic_json(output/'clock.json',{'start_monotonic':meter.start})
    def metered(result,wall,online):
        return {**result,'mode':mode,'execution_started':True,'wall_seconds':wall,'online_seconds':online,
                'model_requests':meter.requests,'usage':usage,
                'usage_complete':len(usage)==meter.requests and all(u is not None for u in usage)}

    def sink(event):
        nonlocal terminal
        event=dict(event)
        if event['event']=='agent_terminal':
            if terminal is not None:raise ContractError('duplicate_agent_terminal')
            now=meter.clock();wall=now-meter.start
            # Only closed, measured motion/settling periods may be deducted.
            online=max(0.,wall-union_duration(meter.closed))
            final=normalize_result(event['result'],context)
            if wall>=limits.wall_seconds or online>=limits.online_seconds:
                final.update(status='budget_exhausted',requested_finish=False,
                             termination_reason='wall_time_limit' if wall>=limits.wall_seconds else 'online_time_limit')
            elif meter.active and final['status']=='completed':
                final.update(status='failed',termination_reason='unclosed_phase_events')
            terminal={'terminal_monotonic':now,'result':metered(final,wall,online)}
            atomic_json(output/'terminal.json',terminal)
            events.write(json.dumps({'event':'agent_terminal','monotonic_time':now,'elapsed_wall_seconds':wall})+'\n')
            events.flush()
            return
        if terminal is not None:raise ContractError('task_event_after_terminal')
        meter.event(event)
        if event['event']=='model_request_completed':usage.append(event.get('usage'))
        allowed={'event','operation_id','phase','usage','request_id','request_path','response_path',
                 'tool_name','arguments','result_path','image_ids','status','reason','error',
                 'capture_session_id','episode','sim_time','image_id','execution_seconds'}
        event={k:v for k,v in event.items() if k in allowed}
        event['elapsed_wall_seconds']=meter.times()[0]
        event['monotonic_time']=meter.clock()
        events.write(json.dumps(event,ensure_ascii=False,allow_nan=False)+'\n');events.flush()
    try:
        task=asyncio.create_task(module.arun_task(instruction,policy=context['policy'],snapshot_id=context['snapshot_id'],
            run_id=context['run_id'],session_id=context['run_id'],limits=limits.to_dict(),event_sink=sink,artifact_dir=str(output)))
        while not task.done():
            done,_=await asyncio.wait([task],timeout=.05)
            if not done:
                if terminal is None:meter.check()
                elif meter.clock()-terminal['terminal_monotonic']>=CLEANUP_GRACE_SECONDS:break
        if terminal is None:
            raw=task.result();meter.check()
            result=normalize_result(raw,context)
            if meter.active:result.update(status='failed',termination_reason='unclosed_phase_events')
        else:
            result=dict(terminal['result'])
            if task.done():
                try:
                    raw=task.result()
                    if isinstance(raw,dict):
                        result['report']=raw.get('report','')
                        result['agent_cleanup_stop']=raw.get('cleanup_stop')
                except Exception as exc:result['agent_cleanup_error']=str(exc)
            else:result['agent_cleanup_timeout']=True
    except BudgetExceeded as exc:result={**context,'status':'budget_exhausted','termination_reason':str(exc),'requested_finish':False}
    except asyncio.CancelledError:result={**context,'status':'cancelled','termination_reason':'external_cancellation','requested_finish':False}
    except Exception as exc:result={**context,'status':'failed','termination_reason':type(exc).__name__+':'+str(exc),'requested_finish':False}
    finally:
        wall,online=meter.times()
        if task is not None and not task.done():
            task.cancel()
            await asyncio.wait([task],timeout=2.)
            if not task.done():result['cancellation_pending']=True
        if terminal is None:
            result=metered(result,wall,online)
        else:
            # The agent can emit its terminal event while unwinding task.cancel().
            copy_terminal_measurements(result,terminal['result'])
        events.close()
    (output/'agent_return.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2,default=str)+'\n')
    # Agent outcome is frozen before independent cleanup; cleanup cannot award success.
    try:result['cleanup_stop']=await stop_callback()
    except Exception as exc:result['cleanup_error']=type(exc).__name__+':'+str(exc)
    atomic_json(output/'result.json',result)
    return result

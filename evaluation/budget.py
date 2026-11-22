"""A deterministic pooled pilot budget; all failed attempts remain in the pool."""
import math


def freeze_budget(records):
    """Require the full 2-model x 3-policy x 4-task pilot before freezing."""
    return _freeze(records,2)


def freeze_single_model_budget(records):
    """A separately labeled 12-record phase-two budget; does not replace the 24-run study."""
    normalized=[{**r,'status':'stopped' if r['status']=='completed' else r['status']} for r in records]
    result = {**_freeze(normalized,1),'scope':'single_model_phase2'}
    result['pilot_not_completed_count'] = result['pilot_failed_count']
    if all('independent_success' in r for r in records):
        verdicts = [r['independent_success'] for r in records]
        result.update(pilot_failed_count=sum(v is False for v in verdicts),
                      pilot_pending_review=sum(v is None for v in verdicts),
                      pilot_success_count=sum(v is True for v in verdicts),
                      failure_count_basis='independent_score')
    else:
        result['failure_count_basis'] = 'legacy_agent_terminal_status'
    return result


def _freeze(records,model_count):
    count=model_count*3*4
    if len(records)!=count:raise ValueError(f'pilot_requires_{count}_records')
    keys={(r['model'],r['policy'],r['task']) for r in records}
    if len(keys)!=count or len({r['model'] for r in records})!=model_count or len({r['task'] for r in records})!=4:raise ValueError('pilot_matrix_incomplete')
    models={r['model'] for r in records};tasks={r['task'] for r in records}
    expected={(m,p,t) for m in models for p in ['task_only','complete','selective'] for t in tasks}
    if keys!=expected:raise ValueError('pilot_matrix_incomplete')
    values=sorted(float(r['online_seconds']) for r in records)
    if any(not math.isfinite(x) or x<0 for x in values):raise ValueError('invalid_pilot_cost')
    pos=.9*(len(values)-1);lo=math.floor(pos);hi=math.ceil(pos)
    p90=values[lo]+(values[hi]-values[lo])*(pos-lo)
    return {'budget_seconds':min(360,max(120,30*math.ceil(1.25*p90/30))),
            'pool_size':count,'percentile':'linear pooled P90; failures included',
            'p90_seconds':p90,'pilot_failed_count':sum(r['status']!='stopped' for r in records)}

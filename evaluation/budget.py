"""A deterministic pooled pilot budget; all failed attempts remain in the pool."""
import math


def freeze_budget(records):
    """Require the full 2-model x 3-policy x 4-task pilot before freezing."""
    if len(records)!=24:raise ValueError('pilot_requires_24_records')
    keys={(r['model'],r['policy'],r['task']) for r in records}
    if len(keys)!=24 or len({r['model'] for r in records})!=2 or len({r['task'] for r in records})!=4:raise ValueError('pilot_matrix_incomplete')
    models={r['model'] for r in records};tasks={r['task'] for r in records}
    expected={(m,p,t) for m in models for p in ['task_only','complete','selective'] for t in tasks}
    if keys!=expected:raise ValueError('pilot_matrix_incomplete')
    values=sorted(float(r['online_seconds']) for r in records)
    if any(not math.isfinite(x) or x<0 for x in values):raise ValueError('invalid_pilot_cost')
    pos=.9*(len(values)-1);lo=math.floor(pos);hi=math.ceil(pos)
    p90=values[lo]+(values[hi]-values[lo])*(pos-lo)
    return {'budget_seconds':min(360,max(120,30*math.ceil(1.25*p90/30))),
            'pool_size':24,'percentile':'linear pooled P90; failures included',
            'p90_seconds':p90,'pilot_failed_count':sum(r['status']!='stopped' for r in records)}

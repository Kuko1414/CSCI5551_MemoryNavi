"""Prepare the one-model 12+60 matrix without executing or relabeling trials."""
import random


def build_matrix(task_set,model='qwen36_35b',seed=5551):
    tasks=task_set['tasks'];pilot=[t for t in tasks if t['split']=='pilot'];main=[t for t in tasks if t['split']=='comparison']
    if len(pilot)!=4 or len(main)!=10 or len({t['id'] for t in tasks})!=14:raise ValueError('phase2_requires_4_plus_10_unique_tasks')
    rng=random.Random(seed);rows=[]
    for group in (pilot,main):
        for task in group:
            for repeat in range(1 if task['split']=='pilot' else 2):
                policies=['task_only','complete','selective'];rng.shuffle(policies)
                for policy in policies:rows.append({'run_id':f'p2_{model}_{task["id"]}_{repeat}_{policy}',
                    'model':model,'task_id':task['id'],'split':task['split'],'repeat':repeat,'policy':policy,
                    'start':task['start'],'snapshot_id':task['snapshot_id'],'world_sha256':task['world_sha256']})
    return {'schema_version':2,'seed':seed,'planned_runs':72,'executed_runs':0,'execution_ready':False,
            'scope':'single_model_phase2', 'state':'schedule_template',
            'pilot_requires':['frozen_source_profile_tasks','live_agent_preflight'],
            'comparison_requires':['frozen_source_profile_tasks','scored_pilot','frozen_pilot_budget'],
            'rows':rows}

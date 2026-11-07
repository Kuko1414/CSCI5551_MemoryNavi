#!/usr/bin/env python3
"""Generate a deterministic matched 120-run plan without executing any model."""
import argparse,json,random
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def build_matrix(profiles=('qwen36_35b','qwen38_27b'),seed=5551):
    if len(set(profiles))!=2:raise ValueError('two_distinct_model_profiles_required')
    config=json.loads((ROOT/'configs/models.json').read_text())
    allowed=json.loads((ROOT/'configs/model_allowlist.json').read_text())['allowed_base_models']
    for name in profiles:
        if config[name]['base_model_id'] not in allowed:raise ValueError('model_not_allowed')
    tasks=json.loads((ROOT/'evaluation/tasks.json').read_text());rng=random.Random(seed);rows=[]
    for profile in profiles:
        for task in tasks:
            for repeat in range(2):
                policies=['task_only','complete','selective'];rng.shuffle(policies)
                for policy in policies:
                    rows.append({'profile':profile,'base_model_id':config[profile]['base_model_id'],
                                 'task':task['id'],'layout':task['layout'],'repeat':repeat,'policy':policy,
                                 'start':task['start'],'instruction':task['instruction'],
                                 'run_id':f"formal_{profile}_{task['id']}_{repeat}_{policy}"})
    return {'schema_version':1,'seed':seed,'planned_runs':len(rows),'executed_runs':0,
            'execution_ready':False,'blockers':['two model deployments and provenance not frozen','complete pilot budget not frozen'],
            'rows':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='results/planned_matrix.json');a=p.parse_args()
    data=build_matrix();out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(f"Saved {data['planned_runs']} planned runs; no trials executed; formal gates remain pending.")

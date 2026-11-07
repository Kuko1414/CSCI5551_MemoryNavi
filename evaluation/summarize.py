#!/usr/bin/env python3
"""Summarize every development attempt without promoting it to a benchmark."""
import csv,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
rows=[]
for p in sorted((ROOT/'results/evaluation').glob('*/report.json')):
    report=json.loads(p.read_text());result=report['result'];evaluation=report['evaluation']
    events=ROOT/'results/runs'/p.parent.name/'events.jsonl'
    responses=[]
    if events.exists():
        responses=[json.loads(line) for line in events.read_text().splitlines() if json.loads(line).get('event')=='model_response']
    known=[r['usage'] for r in responses if r.get('usage') and isinstance(r['usage'].get('prompt_tokens'),int)]
    rows.append({'run_id':p.parent.name,'scope':'development_only','mode':report['mode'],
                 'task':report['task']['id'],'policy':report['policy'],'status':result['status'],
                 'success':evaluation['success'],'reason':result['reason'],
                 'model_calls':result.get('model_calls'),'prompt_tokens_known_sum':sum(u['prompt_tokens'] for u in known),
                 'usage_complete':len(known)==result.get('model_calls') if report['mode']=='model' else None,
                 'online_seconds':result.get('online_seconds'),'path_length_m':evaluation.get('path_length_m'),
                 'distance_m':evaluation.get('distance_m'),'contacts':evaluation.get('contact_count'),
                 'world_sha256':report['world_sha256'],'report':str(p.relative_to(ROOT))})
out=ROOT/'results/development_summary.csv'
if rows:
    with out.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
print(f'{len(rows)} development attempts retained. No formal success rate or model ranking computed. {out}')

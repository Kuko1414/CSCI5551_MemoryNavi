#!/usr/bin/env python3
"""Run deterministic physical approach checks, retaining each failure separately."""
import argparse,json,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--layout',choices=['layout_a','layout_b'],required=True)
    p.add_argument('--tag',required=True);a=p.parse_args()
    tasks=[t for t in json.loads((ROOT/'evaluation/tasks.json').read_text()) if t['layout']==a.layout]
    rows=[]
    for t in tasks:
        rid=f"qualify_{a.tag}_{t['id']}"
        cmd=['docker','exec','csci5551-room-memory','/usr/local/bin/room-memory-entrypoint','python3','/project/evaluation/run_episode.py','--task',t['id'],'--mode','geometric','--run-id',rid]
        start=time.monotonic();r=subprocess.run(cmd,capture_output=True,text=True)
        path=ROOT/'results/evaluation'/rid/'report.json'
        row={'task':t['id'],'run_id':rid,'exit_code':r.returncode,'wall_seconds':time.monotonic()-start,
             'report':str(path.relative_to(ROOT)) if path.exists() else None}
        if path.exists():row['evaluation']=json.loads(path.read_text())['evaluation']
        else:row['error']=(r.stderr+r.stdout)[-2000:]
        rows.append(row);print(json.dumps(row),flush=True)
        out=ROOT/'results/qualification';out.mkdir(parents=True,exist_ok=True)
        (out/f'{a.tag}_{a.layout}.json').write_text(json.dumps(rows,indent=2)+'\n')
    if any(r['exit_code'] for r in rows):raise SystemExit(1)


if __name__=='__main__':main()

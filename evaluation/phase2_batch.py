"""Run the paired phase-two schedule on one robot and one local model."""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from spatial_memory.frames import atomic_json
from .budget import freeze_single_model_budget
from .matrix_v2 import build_matrix
from .request_profile import derive_seed
from .ros_io import default_container

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'evaluation/phase2'
DEFAULT_PROFILE = ROOT / 'configs/phase2_spark_nothink_v2.json'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_csv(path, rows):
    with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8',
                                     dir=path.parent, delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    os.replace(f.name, path)


def freeze_protocol(root, args):
    tasks = load(DATA/'tasks.json')
    matrix = load(DATA/'matrix.json')
    if matrix['rows'] != build_matrix(tasks, seed=matrix['seed'])['rows']:
        raise ValueError('saved matrix and task definitions disagree')
    snapshot = ROOT/'memory/complete_apartment/snapshot_v1'
    version = snapshot/(snapshot/'CURRENT').read_text().strip()
    manifest = load(version/'manifest.json')
    profile_path = args.profile
    if profile_path is None:
        profile_path = root/'profile.json' if (root/'protocol.json').exists() else DEFAULT_PROFILE
    profile_bytes = profile_path.read_bytes()
    profile = json.loads(profile_bytes)
    answers = load(DATA/'answers.private.json')
    if not (manifest['snapshot_id'] == tasks['snapshot_id'] == profile['snapshot_id'] == answers['snapshot_id']):
        raise ValueError('snapshot mismatch')
    world = hashlib.sha256((ROOT/'assets/worlds/complete_apartment.wbt').read_bytes()).hexdigest()
    if any(row['world_sha256'] != world for row in matrix['rows']):
        raise ValueError('world does not match the schedule')
    # A source commit identifies the binary/tool code used by both phases.
    source_paths = ['agent', 'spatial_memory', 'evaluation', 'ros2_ws/src', 'configs', 'scripts', 'docker', 'uv.lock']
    changed = subprocess.check_output(['git','status','--porcelain','--',*source_paths], cwd=ROOT, text=True)
    if changed.strip():
        raise ValueError('freeze the trial source/configuration in a commit before starting: '+changed.strip())
    commit = subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip()
    settings = {'matrix':matrix, 'tasks':tasks, 'answers.private':answers, 'profile':profile}
    protocol = {'source_commit':commit, 'world_sha256':world, 'snapshot_id':manifest['snapshot_id'],
                'phase_files':{k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
                               for k,v in settings.items()}, 'profile_id':profile['profile_id'],
                'visibility':'one blinded reviewer; uncertain cases require second review'}
    if (root/'protocol.json').exists():
        if load(root/'protocol.json') != protocol:
            raise ValueError('protocol changed; keep this batch and start a new version')
    else:
        for name in ('matrix', 'tasks', 'answers.private'):
            atomic_json(root/(name+'.json'),settings[name])
        (root/'profile.json').write_bytes(profile_bytes)
        atomic_json(root/'protocol.json',protocol)
    return tasks, matrix, profile


def phase_rows(root, phase):
    return [row for row in load(root/'matrix.json')['rows'] if row['split']==phase]


def attempts(root, row):
    slot = root/'trials'/row['run_id']
    return sorted(slot.glob('attempt-*')) if slot.is_dir() else []


def run_folder(root, row):
    history = attempts(root,row)
    return history[-1]/row['run_id'] if history else None


def state_of(folder):
    if folder is None:
        return 'not_started', {}, {}
    if not (folder/'report.json').exists():
        started = (folder/'agent_run/agent/clock.json').is_file()
        return ('started_without_terminal_report' if started else 'preflight_without_report'), {}, {}
    report = load(folder/'report.json')
    result = report.get('result',report)
    if result.get('execution_started') is not True:
        return 'not_started', result, report
    return 'finished', result, report


def summarize_case(root, row):
    folder = run_folder(root,row)
    state,result,report = state_of(folder)
    score = report.get('evaluation',{})
    if folder and (folder/'human_score.json').exists():
        score = load(folder/'human_score.json')['evaluation']
    pending = score.get('reason')=='pending_visibility_review'
    taskdir = next(folder.glob('agent_run/agent/task-*'),None) if folder else None
    usages, requests, responses = [], [], []
    events = []
    if taskdir:
        requests = sorted((taskdir/'requests').glob('*.json'))
        responses = sorted((taskdir/'responses').glob('*.json'))
        usages = [u for f in responses if (u:=load(f).get('usage')) is not None]
        if (taskdir/'events.jsonl').exists():
            with (taskdir/'events.jsonl').open() as stream:
                # The last line may still be written during an operator status check.
                events = [json.loads(line) for line in stream if line.endswith('\n')]
    calls = [e.get('tool_name') for e in events if e['event']=='tool_started']
    request_errors = [e['error'] for e in events if e['event']=='model_request_failed' and e.get('error')]
    metadata = load(folder.parent/'attempt.json') if folder and (folder.parent/'attempt.json').exists() else {}
    truth = {}
    if folder and (folder/'latest.json').exists():
        last = load(folder/'latest.json').get('truth',{})
        if (last.get('episode'),last.get('capture_session_id')) == (result.get('episode'),result.get('capture_session_id')):
            truth = last
    terminal_distance = None
    if truth:
        from spatial_memory.approach import boundary_distance
        acceptable = load(root/'answers.private.json')['answers'][row['task_id']]['acceptable_target_ids']
        distances = [boundary_distance(truth['pose'][:2],truth['objects'][oid]['aabb'])
                     for oid in acceptable if oid in truth.get('objects',{})]
        terminal_distance = min(distances, default=None)
    peak = None
    if state=='finished' and (folder/'telemetry.jsonl').exists():
        with (folder/'telemetry.jsonl').open() as data:
            peak = max((r['data']['used_bytes'] for line in data if (r:=json.loads(line))['kind']=='resources'),default=None)
    return {'run_id':row['run_id'], 'model':row['model'], 'task':row['task_id'], 'repeat':row['repeat'],
            'policy':row['policy'], 'seed':metadata.get('seed'), 'cache_salt':metadata.get('cache_salt'),
            'slot_state':state, 'status':result.get('status'), 'termination_reason':result.get('termination_reason'),
            'request_errors':'|'.join(request_errors),
            'agent_requested_finish':result.get('requested_finish'), 'agent_declared_complete':result.get('status')=='completed' if result else None,
            'independent_success':score.get('success') if state=='finished' and not pending else None,
            'score_reason':score.get('reason'), 'pending_review':pending, 'score_available':score.get('score_available'),
            'confirmation_image_id':result.get('confirmation_image_id'), 'stop_observation_id':result.get('stop_observation_id'),
            'confirmation_distance_m':score.get('distance_m'), 'terminal_distance_m':terminal_distance,
            'path_length_m':truth.get('path_length_m',score.get('path_length_m')), 'contacts':score.get('contact_count'),
            'cleanup_stop':result.get('cleanup_stop',{}).get('status'),
            'model_requests':result.get('model_requests',len(requests) if taskdir else None), 'responses':len(responses) if taskdir else None,
            'input_tokens_returned':sum(u['prompt_tokens'] for u in usages if u.get('prompt_tokens') is not None)
                                    if any(u.get('prompt_tokens') is not None for u in usages) else None,
            'output_tokens_returned':sum(u['completion_tokens'] for u in usages if u.get('completion_tokens') is not None)
                                     if any(u.get('completion_tokens') is not None for u in usages) else None,
            'usage_complete':(len(usages)==len(requests)==result.get('model_requests') and
                              all(u.get('prompt_tokens') is not None and u.get('completion_tokens') is not None
                                  for u in usages)) if state=='finished' else None,
            'online_seconds':result.get('online_seconds'), 'wall_seconds':result.get('wall_seconds'),
            'navigation_attempts':sum(name in ('navigate_to','approach_target') for name in calls) if taskdir else None,
            'recover_navigation_calls':calls.count('recover_navigation') if taskdir else None, 'host_memory_peak_bytes':peak,
            'attempt_dir':str(folder.relative_to(root)) if folder else None}


def summarize(root,phase):
    rows=[summarize_case(root,row) for row in phase_rows(root,phase)]
    write_csv(root/(phase+'.csv'),rows)
    completed=[r for r in rows if r['slot_state']=='finished']
    print(f'{phase}: {len(completed)}/{len(rows)} finished, '
          f'{sum(r["independent_success"] is True for r in rows)} confirmed, '
          f'{sum(r["pending_review"] for r in rows)} awaiting review',flush=True)
    if phase=='pilot' and len(completed)==12 and all(r['online_seconds'] is not None for r in rows):
        budget=freeze_single_model_budget(rows)
        budget['online_seconds_by_run']={r['run_id']:r['online_seconds'] for r in rows}
        budget['comparison_ready']=all(r['independent_success'] is not None and r['cleanup_stop']=='stopped' for r in rows)
        atomic_json(root/'budget.json',budget)
    return rows


def run_batch(args):
    import fcntl
    root=args.output.resolve()
    root.relative_to(ROOT)
    root.mkdir(parents=True,exist_ok=True)
    with (root/'.batch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        tasks,matrix,profile=freeze_protocol(root,args)
        phase=args.phase
        if not (tasks.get('frozen_for_model_trials') or phase in tasks.get('frozen_splits',[])):
            raise ValueError(f'{phase} task definitions must be frozen first')
        limits=dict(profile[f'{phase}_limits'])
        if phase=='comparison':
            summarize(root,'pilot')
            if not (root/'budget.json').exists() or not load(root/'budget.json')['comparison_ready']:
                raise ValueError('comparison requires 12 complete pilot records, budget and resolved visibility grades')
            limits['online_seconds']=load(root/'budget.json')['budget_seconds']
        for row in phase_rows(root,phase):
            run_id=row['run_id']
            old=run_folder(root,row)
            state,result,_=state_of(old)
            if result.get('cleanup_stop',{}).get('status') not in ('stopped',None):
                raise RuntimeError('independent cleanup not confirmed: '+str(old))
            if state=='finished':
                if result.get('cleanup_stop',{}).get('status')!='stopped':
                    raise RuntimeError('missing independent stop: '+str(old))
                continue
            if state in ('preflight_without_report','started_without_terminal_report'):
                raise RuntimeError('unfinished attempt; inspect worker and robot before resuming: '+str(old))
            attempt=root/'trials'/run_id/f'attempt-{len(attempts(root,row))+1:03d}'
            attempt.mkdir(parents=True)
            seed=derive_seed(row['task_id'],row['repeat'],profile['master_seed'])
            salt=uuid4().hex
            atomic_json(attempt/'attempt.json',dict(row,seed=seed,cache_salt=salt,limits=limits,
                        source_commit=load(root/'protocol.json')['source_commit'],profile_id=profile['profile_id']))
            env=dict(os.environ, QWEN_MODEL=profile['served_model'],QWEN_BASE_URL=profile['endpoint'],QWEN_API_KEY='local',
                     ROBOT_DOCKER_CONTAINER=args.container,
                     ROOM_MEMORY_PHASE2_PROFILE=str(root/'profile.json'),ROOM_MEMORY_TRIAL_SEED=str(seed),ROOM_MEMORY_CACHE_SALT=salt)
            command=[sys.executable,'-m','evaluation.run_native','run','--task',row['task_id'],'--policy',row['policy'],
                     '--container',args.container,'--tasks',str(root/'tasks.json'),'--answers',str(root/'answers.private.json'),
                     '--max-requests',str(limits['max_requests']),'--wall-seconds',str(limits['wall_seconds']),
                     '--online-seconds',str(limits['online_seconds']),'--output',str(attempt/run_id)]
            print('Starting',run_id,flush=True)
            with (attempt/'launcher.log').open('x') as log:
                subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
            state,result,_=state_of(attempt/run_id)
            print(run_id, state,result.get('status'),result.get('termination_reason'),flush=True)
            summarize(root,phase)
            if state!='finished' or result.get('cleanup_stop',{}).get('status')!='stopped':
                raise RuntimeError('launch or independent stop failed; see '+str(attempt))
            if result.get('termination_reason')=='operator_interrupt':
                return
        summarize(root,phase)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='op',required=True)
    for name in ('run','summarize','review','grade'):
        p=sub.add_parser(name)
        p.add_argument('--output',required=True,type=Path,help='Batch directory, shared by pilot and comparison')
        p.add_argument('--phase',choices=['pilot','comparison'],default='pilot')
        if name=='run':
            p.add_argument('--container',default=default_container())
            p.add_argument('--profile', type=Path, help='New batches default to no-thinking v2. Resume uses the batch profile.')
        if name=='review':
            p.add_argument('--references',type=Path,default=DATA/'review_references/references.json')
        if name=='grade':
            p.add_argument('--labels',type=Path,required=True)
    a=parser.parse_args();root=a.output.resolve()
    if a.op=='run':run_batch(a)
    elif a.op=='summarize':summarize(root,a.phase)
    else:
        from .phase2_review import prepare,grade
        if a.op=='review':prepare(root,a.phase,a.references)
        else:grade(root,a.phase,a.labels);summarize(root,a.phase)


if __name__=='__main__':
    main()

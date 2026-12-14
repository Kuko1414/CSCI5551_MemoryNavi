#!/usr/bin/env python3
"""Native-agent evaluation entry; policy-unready backends fail before robot reset."""
import argparse,asyncio,json,os,subprocess,sys,time
from pathlib import Path
from .contracts import RunLimits,check_backend
from .supervisor import load_backend,supervise
from .runner import run_agent_episode
from .ros_io import RosIO,default_container
from .scoring_v2 import score_episode,score_room_photo
from spatial_memory.snapshot import Snapshot

ROOT=Path(__file__).resolve().parents[1]


def read_truth(folder):
    p=folder/'telemetry.jsonl'
    return [r['data'] for line in p.read_text().splitlines() if (r:=json.loads(line))['kind']=='truth'] if p.exists() else []


def wait_ready(folder,episode,timeout=20.):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        p=folder/'latest.json'
        if p.exists():
            data=json.loads(p.read_text());state=data.get('state',{})
            if state.get('episode')==episode:
                if state['status']=='baseline_mismatch':raise RuntimeError('scene_baseline_mismatch:'+json.dumps(state))
                if state['status']=='ready' and data.get('truth',{}).get('episode')==episode:return data
        time.sleep(.05)
    raise TimeoutError('evaluation_baseline_not_ready')


def assess_capture(folder, result, answer, assessment, snapshot, visibility=None):
    truth = read_truth(folder)
    ids = answer['acceptable_target_ids']
    if assessment == 'strict':
        return score_episode(result, truth, ids, visibility)
    if assessment != 'room_photo':
        raise ValueError('unknown_assessment')
    image = result.get('confirmation_image_id')
    saw_frame = False
    if image:
        for p in folder.glob('agent_run/agent/task-*/context/request*.json'):
            audit = json.loads(p.read_text())
            response=p.parent.parent/'responses'/p.name
            if (response.is_file() and audit.get('purpose') != 'finish_review' and
                    any(v.get('image_id')==image and v.get('variant') in ('front','left','right')
                        for v in audit.get('images', []))):
                saw_frame = True
                break
    return score_room_photo(result, truth, ids, snapshot.geometry['rooms'],
                            {oid:snapshot.objects[oid]['room_id'] for oid in ids}, saw_frame, visibility)


def run_case(args):
    mode = 'supplemental' if args.supplemental_model else 'research'
    if args.supplemental_model:
        os.environ['ROOM_MEMORY_SUPPLEMENTAL_MODEL'] = args.supplemental_model
    check=check_backend(load_backend(args.backend), args.supplemental_model or 'Qwen/Qwen3.6-35B-A3B')
    if not check['ready'] or check['execution_kind']!='real':
        out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
        report={'status':'not_started','termination_reason':'agent_contract_not_ready','capabilities':check,'execution_started':False}
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));return
    snapshot=Snapshot(args.snapshot, verify=False);public=json.loads(Path(args.tasks).read_text())
    private=json.loads(Path(args.answers).read_text())
    if public['snapshot_id']!=snapshot.manifest['snapshot_id'] or private['snapshot_id']!=public['snapshot_id']:raise ValueError('snapshot_task_version_mismatch')
    task=dict(next(t for t in public['tasks'] if t['id']==args.task));answer=private['answers'][args.task]
    assessment=task.get('assessment','strict')
    if assessment!=getattr(args,'assessment','strict'):raise ValueError('task_assessment_mismatch')
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    relative=out.relative_to(ROOT);remote='/project/'+str(relative);io=RosIO(args.container)
    recorder=subprocess.Popen(io.command('/project/evaluation/record_native.py',remote),stdout=(out/'recorder.log').open('w'),stderr=subprocess.STDOUT)
    result={'status':'not_started','termination_reason':'preflight_incomplete','mode':args.command,'execution_started':False}
    try:
        reset=io.call({'operation':'reset','pose':task['start']})
        if reset.get('status')!='reset':raise RuntimeError(str(reset))
        ready=wait_ready(out,reset['episode']);truth=ready['truth']
        context={'run_id':out.name,'task_id':task['id'],'policy':args.policy,
                 'snapshot_id':snapshot.manifest['snapshot_id'],'capture_session_id':truth['capture_session_id'],'episode':reset['episode']}
        (out/'task.json').write_text(json.dumps(task,ensure_ascii=False,indent=2)+'\n')
        limits=RunLimits(args.max_requests,args.wall_seconds,args.online_seconds)
        worker_env = dict(os.environ, ROBOT_DOCKER_CONTAINER=io.container,
                          ROOM_MEMORY_SNAPSHOT=str(Path(args.snapshot).resolve()))
        result=supervise(args.backend,task['instruction'],context,limits,out/'agent_run',io.stop,
                         worker_env=worker_env, mode=mode)
    except Exception as exc:
        # Preserve whether the research worker actually crossed its start boundary.
        # A reset failure can be retried as preflight; failures after clock.json belong to the slot.
        if (out/'agent_run/agent/clock.json').is_file():
            result.update(context, execution_started=True)
        result.update(status='failed',termination_reason=type(exc).__name__+':'+str(exc))
    finally:
        try:cleanup=io.stop()
        except Exception as exc:cleanup={'status':'error','reason':str(exc)}
        time.sleep(.2)
        subprocess.run(['docker','exec',args.container,'pkill','-f','[r]ecord_native.py '+remote],capture_output=True)
        try:recorder.wait(timeout=5)
        except subprocess.TimeoutExpired:recorder.terminate();recorder.wait(timeout=5)
    result['cleanup_stop']=cleanup
    evaluation=assess_capture(out,result,answer,assessment,snapshot)
    report={'task':task,'result':result,'evaluation':evaluation,'mode':mode if args.supplemental_model else args.command,'snapshot_id':snapshot.manifest['snapshot_id']}
    if assessment!='strict':report['assessment']=assessment
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    check=sub.add_parser('check');check.add_argument('--backend',default='agent.runner')
    rescore=sub.add_parser('rescore',help='Recompute from saved truth; preserve the original report.')
    rescore.add_argument('--run',required=True);rescore.add_argument('--visibility')
    rescore.add_argument('--answers',default='evaluation/phase2/answers.private.json');rescore.add_argument('--output',required=True)
    worker=sub.add_parser('worker');worker.add_argument('--control',required=True)
    p=sub.add_parser('run')
    p.add_argument('--supplemental-model', choices=json.loads((ROOT/'configs/model_allowlist.json').read_text())['supplemental_navigation_models'],
                   help='Run a separate deployment comparison, with its own output directory and model identity.')
    p.add_argument('--assessment',choices=['strict','room_photo'],default='strict')
    p.add_argument('--task',required=True);p.add_argument('--output',required=True)
    p.add_argument('--tasks',default='evaluation/phase2/tasks.json');p.add_argument('--answers',default='evaluation/phase2/answers.private.json')
    p.add_argument('--snapshot',default='memory/complete_apartment/snapshot_v1');p.add_argument('--container',default=default_container())
    p.add_argument('--backend',default='agent.runner');p.add_argument('--policy',choices=['task_only','complete','selective'],default='selective')
    p.add_argument('--max-requests',type=int,default=RunLimits.max_requests);p.add_argument('--wall-seconds',type=float,default=1200.);p.add_argument('--online-seconds',type=float,default=720.)
    rescore.add_argument('--snapshot',default='memory/complete_apartment/snapshot_v1')
    a=parser.parse_args()
    if a.command=='check':print(json.dumps(check_backend(load_backend(a.backend)),indent=2));return
    if a.command=='rescore':
        folder=Path(a.run);report=json.loads((folder/'report.json').read_text())
        answers=json.loads(Path(a.answers).read_text())
        if answers['snapshot_id']!=report['snapshot_id']:raise ValueError('answer_snapshot_mismatch')
        visibility=json.loads(Path(a.visibility).read_text()) if a.visibility else None
        assessment=report['task'].get('assessment','strict')
        if report.get('assessment','strict')!=assessment:raise ValueError('report_assessment_mismatch')
        snapshot=Snapshot(a.snapshot, verify=False) if assessment=='room_photo' else None
        if snapshot and snapshot.manifest['snapshot_id']!=report['snapshot_id']:raise ValueError('photo_snapshot_mismatch')
        result=assess_capture(folder,report['result'],answers['answers'][report['task']['id']],assessment,snapshot,visibility)
        with Path(a.output).open('x') as stream:
            json.dump({'source_report':str(folder/'report.json'),'visibility_review':visibility,'evaluation':result},stream,indent=2)
            stream.write('\n')
        print(json.dumps(result));return
    if a.command=='worker':
        c=json.loads(Path(a.control).read_text())
        async def cleanup():return {'status':'deferred_to_parent_supervisor'}
        loop=asyncio.new_event_loop()
        loop.run_until_complete(run_agent_episode(load_backend(c['backend']),c['instruction'],c['context'],RunLimits(**c['limits']),c['output'],cleanup,c['mode']))
        # Parent owns process-tree termination and independent ROS cleanup.
        sys.stdout.flush()
        while True:time.sleep(1.)
    run_case(a)


if __name__=='__main__':main()

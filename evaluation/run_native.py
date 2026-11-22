#!/usr/bin/env python3
"""Native-agent evaluation entry; policy-unready backends fail before robot reset."""
import argparse,asyncio,json,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .contracts import RunLimits,check_backend
from .supervisor import load_backend,supervise
from .runner import run_agent_episode
from .ros_io import RosIO
from .scoring_v2 import score_episode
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


def run_case(args):
    if args.command=='run':
        check=check_backend(load_backend(args.backend))
        if not check['ready'] or check['execution_kind']!='real':
            out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
            report={'status':'not_started','termination_reason':'agent_contract_not_ready','capabilities':check,'execution_started':False}
            (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));return
    snapshot=Snapshot(args.snapshot, verify=False);public=json.loads(Path(args.tasks).read_text())
    private=json.loads(Path(args.answers).read_text())
    if public['snapshot_id']!=snapshot.manifest['snapshot_id'] or private['snapshot_id']!=public['snapshot_id']:raise ValueError('snapshot_task_version_mismatch')
    task=dict(next(t for t in public['tasks'] if t['id']==args.task));answer=private['answers'][args.task]
    if args.command=='geometric' and args.start is not None:
        task['original_start']=task['start'];task['start']=args.start;task['diagnostic_start_override']=True
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    relative=out.relative_to(ROOT);remote='/project/'+str(relative);io=RosIO(args.container)
    recorder=subprocess.Popen(io.command('/project/evaluation/record_native.py',remote),stdout=(out/'recorder.log').open('w'),stderr=subprocess.STDOUT)
    result={'status':'not_started','termination_reason':'preflight_incomplete','mode':args.command,'execution_started':False}
    try:
        reset=io.call({'operation':'reset','pose':task['start']})
        if reset.get('status')!='reset':raise RuntimeError(str(reset))
        ready=wait_ready(out,reset['episode']);truth=ready['truth']
        context={'run_id':out.name,'task_id':task['id'],'policy':args.policy if args.command=='run' else None,
                 'snapshot_id':snapshot.manifest['snapshot_id'],'capture_session_id':truth['capture_session_id'],'episode':reset['episode']}
        (out/'task.json').write_text(json.dumps(task,ensure_ascii=False,indent=2)+'\n')
        if args.command=='geometric':
            oid=answer['acceptable_target_ids'][0];obj=snapshot.objects[oid]
            plan=io.call({'operation':'plan_approach','target':{'aabb':obj['geometry']['aabb'],'source_ref':oid},'timeout_s':30.},timeout=60)
            (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
            if plan['status']!='ready':result={**context,'mode':'geometry_smoke','status':'failed','termination_reason':plan.get('reason',plan['status']),'requested_finish':False}
            else:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future=pool.submit(io.call,{'operation':'execute_goal_pose','goal_pose':plan['goal_pose'],'wall_timeout_s':180.},200)
                    contact=False
                    while not future.done():
                        latest=out/'latest.json'
                        if latest.exists() and json.loads(latest.read_text()).get('truth',{}).get('contact_count',0)>0:
                            contact=True;io.stop();break
                        time.sleep(.05)
                    movement=future.result(timeout=20 if contact else 210)
                    if contact:movement.update(arrived=False,contact_interrupted=True)
                (out/'motion.json').write_text(json.dumps(movement,indent=2)+'\n')
                stop=io.stop();time.sleep(.3)
                frame=next((r for r in read_truth(out) if r['image_id']==movement.get('image_id')),None)
                result={**context,'mode':'geometry_smoke','status':'completed' if movement.get('arrived') else 'failed',
                        'termination_reason':'geometry_controller_completed' if movement.get('arrived') else 'nav2_execution_failed',
                        'completion_source':'geometry_controller','requested_finish':bool(movement.get('arrived')),
                        'confirmation_image_id':movement.get('image_id'),'stop_observation_id':stop.get('observation_id'),
                        'last_motion_end_sim_time':frame['sim_time'] if frame else None,'model_requests':0}
        else:
            limits=RunLimits(args.max_requests,args.wall_seconds,args.online_seconds)
            result=supervise(args.backend,task['instruction'],context,limits,out/'agent_run',io.stop)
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
        if io.runtime=='docker':
            subprocess.run(['docker','exec',args.container,'pkill','-f','[r]ecord_native.py '+remote],capture_output=True)
        elif recorder.poll() is None:
            recorder.terminate()
        try:recorder.wait(timeout=5)
        except subprocess.TimeoutExpired:recorder.terminate();recorder.wait(timeout=5)
    result['cleanup_stop']=cleanup
    evaluation=score_episode(result,read_truth(out),answer['acceptable_target_ids'])
    report={'task':task,'result':result,'evaluation':evaluation,'mode':args.command,'snapshot_id':snapshot.manifest['snapshot_id']}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    check=sub.add_parser('check');check.add_argument('--backend',default='agent.runner')
    rescore=sub.add_parser('rescore',help='Recompute from saved truth; preserve the original report.')
    rescore.add_argument('--run',required=True);rescore.add_argument('--visibility')
    rescore.add_argument('--answers',default='evaluation/phase2/answers.private.json');rescore.add_argument('--output',required=True)
    worker=sub.add_parser('worker');worker.add_argument('--control',required=True)
    for name in ('geometric','run'):
        p=sub.add_parser(name);p.add_argument('--task',required=True);p.add_argument('--output',required=True)
        p.add_argument('--tasks',default='evaluation/phase2/tasks.json');p.add_argument('--answers',default='evaluation/phase2/answers.private.json')
        p.add_argument('--snapshot',default='memory/complete_apartment/snapshot_v1');p.add_argument('--container',default='csci5551-room-memory')
        p.add_argument('--backend',default='agent.runner');p.add_argument('--policy',choices=['task_only','complete','selective'],default='selective')
        p.add_argument('--max-requests',type=int,default=40);p.add_argument('--wall-seconds',type=float,default=1200.);p.add_argument('--online-seconds',type=float,default=720.)
        if name=='geometric':p.add_argument('--start',nargs=3,type=float,help='Diagnostic-only start override; recorded separately from the task definition.')
    a=parser.parse_args()
    if a.command=='check':print(json.dumps(check_backend(load_backend(a.backend)),indent=2));return
    if a.command=='rescore':
        folder=Path(a.run);report=json.loads((folder/'report.json').read_text())
        answers=json.loads(Path(a.answers).read_text())
        if answers['snapshot_id']!=report['snapshot_id']:raise ValueError('answer_snapshot_mismatch')
        visibility=json.loads(Path(a.visibility).read_text()) if a.visibility else None
        result=score_episode(report['result'],read_truth(folder),answers['answers'][report['task']['id']]['acceptable_target_ids'],visibility)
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

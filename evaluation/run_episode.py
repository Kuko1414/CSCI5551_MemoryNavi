#!/usr/bin/env python3
"""Run and score a real episode; hidden answers never enter the task action."""
from __future__ import annotations
import argparse,json,sys,time,threading
from pathlib import Path
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from std_msgs.msg import String
from room_memory_interfaces.action import RunNavigationTask
from room_memory.ros_client import RosClient
from room_memory.geometry import Geometry
from scoring import score

ROOT=Path('/project')


class Recorder(Node):
    def __init__(self,path):
        super().__init__('episode_evaluator');self.rows=[];self.file=path.open('w')
        self.write_lock=threading.Lock();self.closed=False
        self.resources=[];self.resource_file=path.with_name('resources.jsonl').open('w');self.clock_start=time.monotonic()
        self.create_subscription(String,'/evaluation/telemetry',self.receive,50)
        self.create_timer(1.,self.sample_resources)

    def sample_resources(self):
        fields={line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemTotal:','MemAvailable:'))}
        row={'elapsed_s':time.monotonic()-self.clock_start,'system_used_kib':fields['MemTotal']-fields['MemAvailable']}
        with self.write_lock:
            if self.closed:return
            self.resources.append(row);self.resource_file.write(json.dumps(row)+'\n');self.resource_file.flush()

    def receive(self,msg):
        record=json.loads(msg.data)
        with self.write_lock:
            if self.closed:return
            self.rows.append(record);self.file.write(json.dumps(record,separators=(',',':'))+'\n');self.file.flush()

    def seal(self):
        with self.write_lock:
            self.closed=True;self.file.close();self.resource_file.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--task',required=True)
    parser.add_argument('--mode',choices=['geometric','model'],default='model')
    parser.add_argument('--policy',choices=['task_only','complete','selective'],default='selective')
    parser.add_argument('--run-id',required=True);parser.add_argument('--budget',type=float,default=360.)
    args=parser.parse_args();tasks=json.loads((ROOT/'evaluation/tasks.json').read_text())
    pilot=json.loads((ROOT/'evaluation/pilot_tasks.json').read_text())
    task=next(t for t in tasks+pilot if t['id']==args.task)
    target=task.get('target_id') or json.loads((ROOT/'evaluation/answers.json').read_text())[task['id']]
    scene=json.loads((ROOT/'assets/scenes'/f"{task['layout']}.json").read_text())
    obj=next(o for o in scene['objects'] if o['id']==target)
    out=ROOT/'results/evaluation'/args.run_id;out.mkdir(parents=True,exist_ok=False)
    rclpy.init();io=RosClient('episode_client');recorder=Recorder(out/'telemetry.jsonl');io._runner_executor.add_node(recorder)
    start=time.monotonic();result={'status':'failed','reason':'not_started','episode':None,'stop_observation_id':None}
    try:
        epoch=io.reset(task['start']);result['episode']=epoch
        if args.mode=='geometric':
            geometry=Geometry(ROOT/'assets/maps'/f"{task['layout']}.geometry.json")
            goal=geometry.approach(obj['position'],task['start'],obj['size'])
            outcome=io.navigate(goal,timeout=120.)
            time.sleep(.4);obs=io.observe()
            result.update(status='stopped' if outcome['arrived'] else 'failed',reason='geometric_qualification',
                          stop_observation_id=obs.observation_id,goal=goal,online_seconds=0.,model_calls=0)
        else:
            action=ActionClient(io,RunNavigationTask,'/run_navigation_task')
            if not action.wait_for_server(timeout_sec=20.):raise TimeoutError('task_server_unavailable')
            goal=RunNavigationTask.Goal();goal.instruction=task['instruction'];goal.policy=args.policy
            goal.run_id=args.run_id;goal.inference_budget_seconds=args.budget
            handle=io.wait(action.send_goal_async(goal),10.)
            if not handle.accepted:raise RuntimeError('task_goal_rejected')
            response=io.wait(handle.get_result_async(),660.).result
            result=json.loads((Path(response.log_path)/'result.json').read_text())
        time.sleep(.3)
    except Exception as exc:
        result['status']='failed';result['reason']=str(exc)
        try:io.stop()
        except Exception as stop_error:result['reason']+='; stop:'+str(stop_error)
    finally:
        recorder.seal()
        report=dict(task=task,mode=args.mode,policy=args.policy,target_id=target,
                    world_sha256=scene['world_sha256'],result=result,
                    evaluation=score(result,recorder.rows,obj,args.mode),wall_seconds=time.monotonic()-start)
        report['resources']={'scope':'whole host unified memory, all processes; not model/GPU attribution',
                             'peak_system_used_kib':max((r['system_used_kib'] for r in recorder.resources),default=None),
                             'model_peak_memory':None}
        (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False))
        io._runner_executor.remove_node(recorder);recorder.destroy_node();io.close();rclpy.shutdown()
    if not report['evaluation']['success']:raise SystemExit(1)


if __name__=='__main__':main()

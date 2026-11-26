#!/usr/bin/env python3
"""JSON/stdin entry for B3 geometry. Operator config, not an unrestricted AI tool."""
import argparse,json,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import rclpy
from room_memory.approach_backend import RosGeometry


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--geometry',default='/project/assets/maps/complete_apartment.public_geometry.json')
    args=parser.parse_args();request=json.load(sys.stdin);rclpy.init();backend=RosGeometry(args.geometry)
    try:
        op=request['operation']
        if op=='plan_approach':result=backend.plan(request['target'],request.get('start'),request.get('timeout_s',30.),request.get('max_plan_attempts',8))
        elif op=='approach':
            target = request['target']
            plan = backend.plan(target)
            result = {k:plan[k] for k in ('status','reason','goal_pose','source_ref','path_length_m') if k in plan}
            if plan['status'] == 'ready':
                observation_target = target if target.get('within_distance_m') is not None else None
                motion = backend.execute(plan['goal_pose'], observation_target=observation_target)
                result.update(motion)
                result['reason'] = motion.get('reason', 'arrived' if motion['arrived'] else 'nav2_goal_not_reached')
            else:
                result['arrived'] = False
        elif op=='execute_goal_pose':result=backend.execute(request['goal_pose'],request.get('wall_timeout_s',180.))
        elif op=='check_connection':result=backend.connection(request['connection'])
        elif op=='reset':result={'status':'reset','episode':backend.client.reset(request['pose'])}
        elif op=='observe':
            obs,meta=backend.observation(save=True);result={'status':'observed','frame':meta}
        elif op=='stop':result=backend.stop()
        else:raise ValueError('unknown_geometry_operation')
    except Exception as exc:
        result={'status':'error','reason':type(exc).__name__+':'+str(exc)}
        if request.get('operation') in ('execute_goal_pose','approach','reset'):
            try:result['cleanup_stop']=backend.stop()
            except Exception as stop_error:result['cleanup_error']=str(stop_error)
    finally:backend.close();rclpy.shutdown()
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()

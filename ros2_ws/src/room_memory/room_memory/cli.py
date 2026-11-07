"""Small command-line entry points for physical navigation and task actions."""
import argparse,json,math
import rclpy
from .ros_client import RosClient,pose_xyyaw


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['pose','goto','reset']);p.add_argument('coordinates',nargs='*',type=float)
    p.add_argument('--timeout',type=float,default=120.);a=p.parse_args()
    rclpy.init();client=RosClient()
    try:
        if a.command=='pose':print(json.dumps(dict(pose=pose_xyyaw(client.observe().pose))))
        else:
            if len(a.coordinates)!=3:raise ValueError('x y yaw are required')
            if a.command=='reset':print(json.dumps(dict(episode=client.reset(a.coordinates))))
            else:
                result=client.navigate(a.coordinates,a.timeout);pose=pose_xyyaw(client.observe().pose)
                result['actual_pose']=pose;result['xy_error']=math.dist(pose[:2],a.coordinates[:2]);print(json.dumps(result))
                if not result['arrived'] or result['xy_error']>.20:raise SystemExit(1)
    finally:client.close();rclpy.shutdown()

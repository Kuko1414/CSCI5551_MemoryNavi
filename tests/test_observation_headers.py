"""Exercise the real bridge step to prevent shared Header frame mutation."""
from types import SimpleNamespace as S
import time
import numpy as np
import pytest
pytest.importorskip('rclpy')
from geometry_msgs.msg import Twist
from room_memory.sim_bridge import SimBridge


def test_observation_stays_map_when_odom_is_published():
    published={}
    def pub(name):return S(publish=lambda msg:published.__setitem__(name,msg))
    body=S(getPose=lambda:np.eye(4).ravel().tolist(),getVelocity=lambda:[0.]*6,getContactPoints=lambda _:[])
    camera=S(getImage=lambda:bytes(4*4*4),getWidth=lambda:4,getHeight=lambda:4,
             getFov=lambda:1.4,getRecognitionSegmentationImage=lambda:None)
    node=S(tick=4,after_reset=12,robot=S(getTime=lambda:1.),body=body,prev=None,path_length=0.,
           pub_clock=pub('clock'),pub_odom=pub('odom'),tf=S(sendTransform=lambda _:None),
           transform=lambda *args:None,ranges=[1.]*360,raw_ranges=[1.]*360,motion_enabled=False,
           last_command=time.monotonic(),target=Twist(),motors=[S(setVelocity=lambda _:None)],
           contact_count=0,was_contact=False,camera=camera,depth=S(getRangeImage=lambda _:np.ones(16,np.float32)),
           observation_id=0,episode=1,layout='fixture',scene={'world_sha256':'a'*64,'objects':[]},
           capture_session_id='b'*32,pub_frame_info=pub('meta'),pub_rgb=pub('rgb'),pub_depth=pub('depth'),
           pub_info=pub('info'),pub_eval=pub('eval'))
    node.image=lambda *args:SimBridge.image(node,*args)
    SimBridge.step(node)
    assert published['odom'].header.frame_id=='odom'
    assert node.latest[0].header.frame_id=='map'
    assert node.latest_frame_metadata['robot_pose']['frame_id']=='map'

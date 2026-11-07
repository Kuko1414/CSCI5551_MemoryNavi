#!/usr/bin/env python3
"""Ask the existing Webots process to load a known world, then exit."""
import sys
import rclpy
from room_memory_interfaces.srv import LoadWorld
from room_memory.ros_client import RosClient

rclpy.init();client=RosClient('world_switch_client')
try:
    client.stop();service=client.create_client(LoadWorld,'/load_world')
    request=LoadWorld.Request();request.layout=sys.argv[1]
    result=client.service(service,request,5.)
    if not result.accepted:raise SystemExit(result.message)
    print(result.message)
finally:client.close();rclpy.shutdown()

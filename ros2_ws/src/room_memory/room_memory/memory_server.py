"""ROS adapter exposing only explicitly policy-scoped room-memory queries."""
import json,time
from pathlib import Path
import rclpy
from rclpy.node import Node
from room_memory_interfaces.srv import QueryMemory
from .memory import MemoryStore


class MemoryServer(Node):
    def __init__(self):
        super().__init__('memory_server')
        root=Path(self.declare_parameter('project_root','/project').value)
        layout=self.declare_parameter('layout','layout_a').value
        self.store=MemoryStore(root/'memory'/layout/'snapshot_v1')
        self.create_service(QueryMemory,'/query_memory',self.query)

    def query(self,req,res):
        start=time.monotonic()
        try:
            view=self.store.query(req.policy,req.instruction,req.current_room,req.offset)
            res.context_json=json.dumps(view,ensure_ascii=False,separators=(',',':'))
            res.snapshot_id=self.store.manifest['snapshot_id'];res.success=True
        except (ValueError,KeyError) as exc:res.error=str(exc)
        res.retrieval_seconds=time.monotonic()-start;return res


def main(args=None):
    rclpy.init(args=args);node=MemoryServer()
    try:rclpy.spin(node)
    finally:node.destroy_node();rclpy.shutdown()

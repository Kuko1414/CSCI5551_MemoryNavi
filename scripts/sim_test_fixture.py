#!/usr/bin/env python3
"""Test-only Webots controller: movable Solid fixtures and a LaserScan pause.

This wrapper is opt-in through project.py --test-obstacles. The production
sim_bridge has no fixture subscription or world-mutation interface.
"""
import json
from std_msgs.msg import String
from room_memory import sim_bridge


class ScanPublisher:
    def __init__(self, publisher, owner):
        self.publisher, self.owner = publisher, owner

    def publish(self, msg):
        if self.owner.scan_enabled:
            self.publisher.publish(msg)


class FixtureBridge(sim_bridge.SimBridge):
    def __init__(self, robot):
        super().__init__(robot)
        self.scan_enabled = True
        self.pub_scan = ScanPublisher(self.pub_scan, self)
        self.fixture_nodes = []
        self.fixture_reply = self.create_publisher(String, '/test/fixture_state', 10)
        self.create_subscription(String, '/test/fixture_command', self.fixture_command, 10)

    def fixture_command(self, msg):
        command = json.loads(msg.data)
        if 'obstacles' in command:
            for node in self.fixture_nodes:
                node.remove()
            self.fixture_nodes = []
            children = self.robot.getRoot().getField('children')
            for i, row in enumerate(command['obstacles']):
                x,y,sx,sy = [float(row[k]) for k in ('x','y','sx','sy')]
                children.importMFNodeFromString(-1, f'''DEF APF_FIXTURE_{i} Solid {{
                  translation {x} {y} 0.5
                  children [ Shape {{ appearance PBRAppearance {{ baseColor 0.8 0.2 0.1 }}
                    geometry Box {{ size {sx} {sy} 1 }} }} ]
                  boundingObject Box {{ size {sx} {sy} 1 }} }}''')
                self.fixture_nodes.append(self.robot.getFromDef(f'APF_FIXTURE_{i}'))
        if 'scan_enabled' in command:
            self.scan_enabled = bool(command['scan_enabled'])
        self.fixture_reply.publish(String(data=json.dumps(dict(
            command_id=command['command_id'], obstacle_count=len(self.fixture_nodes), scan_enabled=self.scan_enabled))))


if __name__ == '__main__':
    sim_bridge.SimBridge = FixtureBridge
    sim_bridge.main()

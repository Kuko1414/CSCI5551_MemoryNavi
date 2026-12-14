"""Load the apartment's room records and shared navigation map."""
import json
from pathlib import Path


class Snapshot:
    def __init__(self, root):
        self.root = Path(root)
        geometry_path = self.root.parent / "maps/complete_apartment.public_geometry.json"
        self.geometry = json.loads(geometry_path.read_text())
        self.rooms = {}
        self.objects = {}
        for path in sorted(self.root.glob("r*.json")):
            room = json.loads(path.read_text())
            self.rooms[room["room_id"]] = room
            for obj in room["objects"]:
                obj["room_id"] = room["room_id"]
                self.objects[obj["id"]] = obj

        # The map's doorways are also the edges in the room graph.
        self.topology = {"edges": self.geometry["portals"]}
        self.public = {
            "rooms": list(self.rooms),
            "waypoints": [
                dict(id=w["id"], room_id=w["room_id"], xy=xy(w))
                for w in self.geometry["waypoints"]
            ],
            "portals": [
                dict(id=p["id"], rooms=p["rooms"],
                     sides={side["room_id"]: xy(side) for side in p["approach_poses"]})
                for p in self.geometry["portals"]
            ],
        }


def xy(record):
    return [round(v, 2) for v in record["position"][:2]]

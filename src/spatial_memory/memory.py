"""Choose the room records and connections visible in one navigation task."""
import math
import re

from .geometry import room_at_pose
from .snapshot import xy

POLICIES = ("task_only", "complete", "selective")


def matches(name, text):
    return re.search(r"\b" + re.escape(name.casefold()) + r"\b", text) is not None


def matching_names(obj, text):
    return [s for s in [obj["label"], *obj.get("aliases", [])] if matches(s, text)]


def object_score(obj, text):
    name_score = max((3 + len(s.split()) for s in matching_names(obj, text)), default=0)
    attributes = {str(item) for v in obj.get("attributes", {}).values()
                  for item in (v if isinstance(v, list) else [v])}
    return name_score, sum(matches(value, text) for value in attributes)


def rank_rooms(rooms, text):
    # Prefer an explicit room name, using the longer match for "living room 2".
    names = [room["label"] for room in rooms.values() if matches(room["label"], text)]
    ranked = []
    for rid, room in rooms.items():
        label = room["label"]
        if names and (label not in names or any(label != n and label in n for n in names)):
            continue
        name, attribute = max(object_score(obj, text) for obj in room["objects"])
        if names or name or attribute:
            ranked.append((-name, -attribute, rid))
    return [rid for _, _, rid in sorted(ranked)]


def connecting_edges(edges, start, targets):
    """Collect the shortest door chains from the current room to selected rooms."""
    paths = {start: []}
    queue = [start]
    for room in queue:
        for edge in edges:
            a, b = edge["rooms"]
            if room in (a, b):
                other = b if room == a else a
                if other not in paths:
                    paths[other] = paths[room] + [edge["id"]]
                    queue.append(other)
    used = {edge for target in targets for edge in paths.get(target, [])}
    return [edge for edge in edges if edge["id"] in used]


def describe_object(obj, allowed):
    # The planner uses the 3D box. The agent receives a rough center.
    record = {k: obj[k] for k in ("id", "room_id", "label", "aliases", "attributes") if k in obj}
    record["object_center_xy"] = xy(obj)
    links = [link for link in obj.get("relations", []) if link["object_id"] in allowed]
    if links:
        record["relations"] = links
    return record


class MemoryView:
    def __init__(self, snapshot, policy, instruction, pose=None, *, current_room=None, top_k=1):
        self.store = snapshot
        self.policy = policy
        self.instruction = " ".join(instruction.casefold().split())
        self.selected = set()
        self.ranking = []
        self.pose = pose
        self.current_room = current_room or room_at_pose(pose, snapshot.geometry["rooms"])
        if policy == "complete":
            self.selected.update(snapshot.rooms)
        elif policy == "selective":
            self.ranking = rank_rooms(snapshot.rooms, self.instruction)
            self.selected.update(self.ranking[:top_k])
            if self.current_room:
                self.selected.add(self.current_room)

    def update_pose(self, pose):
        self.pose = pose
        self.current_room = room_at_pose(pose, self.store.geometry["rooms"])
        if self.policy == "selective" and self.current_room:
            self.selected.add(self.current_room)

    def expand(self):
        if self.policy != "selective":
            return dict(status="policy_disallows_expansion")
        remaining = self.store.rooms.keys() - self.selected
        if not remaining:
            return dict(status="no_more_rooms")

        def distance(rid):
            if self.pose is None:
                return math.inf, rid
            points = (w["position"] for w in self.store.geometry["waypoints"] if w["room_id"] == rid)
            return min(math.dist(self.pose[:2], p) for p in points), rid

        room = next((r for r in self.ranking if r in remaining), None)
        if room is None:
            room = min(remaining, key=distance)
        self.selected.add(room)
        return dict(status="expanded", added_room_id=room)

    def payload(self):
        selected = [self.store.rooms[rid] for rid in sorted(self.selected)]
        allowed = {obj["id"] for room in selected for obj in room["objects"]}
        rooms = [dict(room_id=r["room_id"], label=r["label"],
                      objects=[describe_object(obj, allowed) for obj in r["objects"]])
                 for r in selected]

        edges = self.store.topology["edges"]
        if not selected:
            edges = []
        elif len(selected) < len(self.store.rooms):
            edges = connecting_edges(edges, self.current_room, self.selected)
        fields = ("id", "rooms", "direction", "status", "traversability")
        connections = [{k: e[k] for k in fields} for e in edges]
        result = dict(policy=self.policy, current_room_id=self.current_room,
                      selected_room_ids=sorted(self.selected), public_geometry=self.store.public,
                      has_more=self.policy == "selective" and len(selected) < len(self.store.rooms),
                      semantic_memory=dict(rooms=rooms, connections=connections))

        matches = [o for r in rooms for o in r["objects"] if matching_names(o, self.instruction)]
        if len(matches) == 1:
            result["named_object_candidate"] = {k: matches[0][k] for k in ("id", "label", "room_id")}
        return result

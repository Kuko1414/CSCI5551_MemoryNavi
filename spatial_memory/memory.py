"""Shared retrieval and task-local memory grants; no ROS or evaluator access."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

from .snapshot import Snapshot

POLICIES = ('task_only', 'complete', 'selective')


def normalized(text):
    return ' '.join(str(text).casefold().split())


def matches(name, text):
    name, text = normalized(name), normalized(text)
    if not name:
        return False
    if re.search(r'[\u3400-\u9fff]', name):
        return name in text
    return re.search(r'(?<![a-z0-9_])' + re.escape(name) + r'(?![a-z0-9_])', text) is not None


def attribute_values(value):
    if isinstance(value, dict):
        return [s for item in value.values() for s in attribute_values(item)]
    if isinstance(value, (tuple, list)):
        return [s for item in value for s in attribute_values(item)]
    return [] if value is None or isinstance(value, bool) else [str(value)]


class MemoryStore:
    def __init__(self, root, top_k=1):
        loaded = root if isinstance(root, Snapshot) else Snapshot(root)
        self.snapshot = loaded
        self.root, self.top_k = loaded.root, top_k
        self.manifest, self.rooms = loaded.manifest, loaded.rooms
        self.topology, self.objects = loaded.topology, loaded.objects
        self.geometry = loaded.geometry

    def rank_details(self, instruction):
        # Prefer a more specific explicit phrase, e.g. living room 2.
        mentions = [(rid, name) for rid, room in self.rooms.items()
                    for name in [room['label'], *room.get('aliases', [])] if matches(name, instruction)]
        explicit = {rid for rid, name in mentions if not any(
            normalized(name) != normalized(other) and normalized(name) in normalized(other)
            for _, other in mentions)}
        ranked = []
        for rid, room in sorted(self.rooms.items()):
            if explicit and rid not in explicit:
                continue
            scores = []
            for obj in room['objects']:
                names = [obj['label'], *obj.get('aliases', [])]
                name_score = max((3 + len(normalized(n).split()) for n in names if matches(n, instruction)), default=0)
                attr_score = sum(matches(v, instruction) for v in set(attribute_values(obj.get('attributes', {}))))
                scores.append((name_score, attr_score))
            name_score, attr_score = max(scores, default=(0, 0))
            if explicit or name_score or attr_score:
                ranked.append(dict(room_id=rid, explicit_room=rid in explicit,
                                   name_score=name_score, attribute_score=attr_score))
        return sorted(ranked, key=lambda r: (not r['explicit_room'], -r['name_score'], -r['attribute_score'], r['room_id']))

    def ranked_rooms(self, instruction):
        return [r['room_id'] for r in self.rank_details(instruction)]

    def connections(self, start, targets):
        # Generic topology paths select records, not executable task routes.
        result = {}
        for target in sorted(targets):
            queue, seen = [(start, [])], {start}
            for room, path in queue:
                if room == target:
                    result.update((edge['id'], edge) for edge in path)
                    break
                for edge in sorted(self.topology['edges'], key=lambda e: e['id']):
                    if room not in edge['rooms']:
                        continue
                    other = next(r for r in edge['rooms'] if r != room)
                    if other not in seen:
                        seen.add(other)
                        queue.append((other, [*path, edge]))
        return [copy.deepcopy(result[k]) for k in sorted(result)]

    def query(self, policy, instruction, current_room, offset=0):
        """Compatibility adapter for the retained ROS research prototype."""
        view = MemoryView(self, policy, instruction, current_room=current_room, top_k=self.top_k)
        if policy == 'selective':
            for _ in range(self.top_k * offset):
                view.expand()
        return view.semantic()


class MemoryView:
    def __init__(self, snapshot, policy, instruction, pose=None, *, current_room=None, top_k=1):
        if policy not in POLICIES:
            raise ValueError('invalid_policy')
        self.store = snapshot if isinstance(snapshot, MemoryStore) else MemoryStore(snapshot)
        self.policy, self.instruction = policy, instruction
        self.snapshot_id = self.store.manifest['snapshot_id']
        self.pose = list(pose) if pose is not None else None
        self.current_room = current_room if current_room in self.store.rooms else self.locate(pose)
        # task_only never builds or searches a semantic index.
        self.ranking = self.store.rank_details(instruction) if policy == 'selective' else []
        self.selected = set()
        if policy == 'complete':
            self.selected.update(self.store.rooms)
        elif policy == 'selective':
            if self.current_room is not None:
                self.selected.add(self.current_room)
            self.selected.update(r['room_id'] for r in self.ranking[:top_k])

    def locate(self, pose):
        if pose is None:
            return None
        from .geometry import room_at_pose
        rooms = (self.store.geometry or {}).get('rooms', [])
        return room_at_pose(pose[:2], rooms)

    def update_pose(self, pose):
        self.pose = list(pose)
        self.current_room = self.locate(pose)
        if self.policy == 'selective' and self.current_room is not None:
            # Prior grants can remain in history; visiting grants that room.
            self.selected.add(self.current_room)

    def expansion_order(self):
        positive = [r['room_id'] for r in self.ranking if r['room_id'] not in self.selected]
        points = (self.store.geometry or {}).get('waypoints', [])
        def distance(rid):
            candidates = [p['position'] for p in points if p['room_id'] == rid]
            return min((math.dist(self.pose[:2], p[:2]) for p in candidates), default=math.inf) if self.pose else math.inf
        rest = sorted(set(self.store.rooms) - self.selected - set(positive), key=lambda rid: (distance(rid), rid))
        return [*positive, *rest]

    def expand(self):
        if self.policy != 'selective':
            return {'status': 'policy_disallows_expansion', 'added_room_id': None}
        remaining = self.expansion_order()
        if not remaining:
            return {'status': 'no_more_rooms', 'added_room_id': None}
        self.selected.add(remaining[0])
        return {'status': 'expanded', 'added_room_id': remaining[0]}

    def semantic(self):
        ids = sorted(self.selected)
        rooms = [copy.deepcopy(self.store.rooms[rid]) for rid in ids]
        all_authorized = self.policy == 'complete' or (self.policy == 'selective' and self.selected == set(self.store.rooms))
        unassigned = [copy.deepcopy(obj) for obj in self.store.objects.values()
                      if obj.get('room_id') not in self.store.rooms] if all_authorized else []
        allowed = {o['id'] for r in rooms for o in r['objects']} | {o['id'] for o in unassigned}
        for obj in [o for r in rooms for o in r['objects']] + unassigned:
            obj['relations'] = [rel for rel in obj.get('relations', []) if rel.get('object_id') in allowed]
        edges = (copy.deepcopy(self.store.topology['edges']) if all_authorized else
                 self.store.connections(self.current_room, ids) if self.policy == 'selective' else [])
        return dict(policy=self.policy, rooms=rooms, connections=edges, unassigned_objects=unassigned,
                    selected_room_ids=ids, has_more=self.policy == 'selective' and bool(self.expansion_order()))

    def payload(self):
        semantic = self.semantic()
        def compact_object(obj):
            row = {k:obj[k] for k in ('id','room_id','label','aliases','attributes') if k in obj}
            if 'position' in obj:
                row['object_center_xy'] = [round(v, 2) for v in obj['position'][:2]]
            if obj.get('relations'):
                row['relations'] = [{k:r[k] for k in ('relation','object_id')} for r in obj['relations']]
            return row

        geometry = self.store.geometry or {}
        public = dict(
            rooms=[r['id'] for r in geometry.get('rooms', [])],
            waypoints=[dict(id=w['id'],room_id=w['room_id'],xy=[round(v,2) for v in w['position']])
                       for w in geometry.get('waypoints', [])],
            portals=[dict(id=e['id'],rooms=e['rooms'],
                          sides={a['room_id']:[round(v,2) for v in a['position']] for a in e.get('approach_poses', [])})
                     for e in geometry.get('portals', [])])
        rooms = [{**{k:r[k] for k in ('room_id','label','aliases') if k in r},
                  'objects':[compact_object(o) for o in r['objects']]} for r in semantic['rooms']]
        edges = [{k:e[k] for k in ('id','rooms','direction','status','traversability') if k in e}
                 for e in semantic['connections']]
        result = dict(schema_version=2, policy=self.policy, snapshot_id=self.snapshot_id,
                      current_room_id=self.current_room, selected_room_ids=semantic['selected_room_ids'],
                      has_more=semantic['has_more'], public_geometry=public,
                      semantic_memory=dict(rooms=rooms,connections=edges,
                                           unassigned_objects=[compact_object(o) for o in semantic['unassigned_objects']]))
        if self.policy != 'task_only':
            candidates = [obj for obj in visible_objects(result['semantic_memory']).values()
                          if any(matches(name, self.instruction)
                                 for name in [obj['label'], *obj.get('aliases', [])])]
            if len(candidates) == 1:
                result['named_object_candidate'] = {
                    key: candidates[0][key] for key in ('id', 'label', 'room_id')
                }
        result['memory_view_id'] = hashlib.sha256(serialize(result).encode()).hexdigest()[:20]
        return result


def serialize(value):
    """Canonical UTF-8 JSON text placed in the model context."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def record_ids(payload):
    semantic = payload['semantic_memory']
    return dict(rooms=sorted(r['room_id'] for r in semantic['rooms']),
                objects=sorted([o['id'] for r in semantic['rooms'] for o in r['objects']] +
                               [o['id'] for o in semantic['unassigned_objects']]),
                connections=sorted(e['id'] for e in semantic['connections']))


def visible_objects(view):
    return {o['id']: o for o in [o for r in view['rooms'] for o in r['objects']] + view.get('unassigned_objects', [])}

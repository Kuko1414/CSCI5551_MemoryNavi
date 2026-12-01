"""Read-only queries over the current navigation task's authorized room memory."""
import json
from typing import Literal

from agno.tools import Toolkit


COLLECTIONS = {'room': 'rooms', 'object': 'objects', 'connection': 'connections'}


class RoomMemoryTools(Toolkit):
    def __init__(self, memory_view=None):
        self.memory_view = memory_view
        super().__init__(name='room_memory', tools=[self.query_room_memory])

    def query_room_memory(
        self,
        kind: Literal['room', 'object', 'connection'] = 'room',
        record_id: str | None = None,
        room_id: str | None = None,
        query: str = '',
        expand: bool = False,
    ) -> dict:
        """Query records in the operator-authorized memory view.

        In research mode room matches return compact metadata, object IDs and public
        waypoints. Object matches include their ID, room, attributes and relations.
        Pass the selected ID to approach_target. Use waypoint xy for exploration.
        Selective expansion adds one room to the current task's view.

        Args:
            kind: room (geometry and semantics), object, or connection (portals/edges).
            record_id: Query one existing instance by its ID.
            room_id: Restrict to a room, its objects or touching connections.
            query: Case-insensitive keyword substring search over names, aliases,
                descriptions and attributes; space-separated terms must all match.
                Empty query lists all records of this kind. Synonyms need recorded aliases.
            expand: In selective policy, authorize exactly one additional room.
                Other policies reject expansion. Filters never grant extra access.

        Returns:
            Matching records, source, semantic counts and geometric-map status.
            Queries use the pinned task view. Previously seen records are not new observations.
            This tool reads existing data without changing files or moving the robot.
        """
        from agent.task_state import CURRENT_TASK
        state = CURRENT_TASK.get()
        view = state.memory_view if state is not None else self.memory_view
        if view is None:
            return dict(status='memory_view_not_initialized', records=[])
        expansion_order = view.expansion_order() if expand and view.policy == 'selective' else []
        expansion = view.expand() if expand else None
        payload = view.payload()
        semantic = payload['semantic_memory']
        public = payload['public_geometry']
        rooms = {rid:{'id':rid} for rid in public['rooms']}
        for room in semantic['rooms']:
            rooms[room['room_id']].update(label=room['label'], aliases=room.get('aliases', []),
                                          object_ids=[obj['id'] for obj in room['objects']])
        for waypoint in public['waypoints']:
            rooms[waypoint['room_id']].setdefault('waypoints', []).append(waypoint)
        objects = {o['id']:o for r in semantic['rooms'] for o in r['objects']}
        objects.update((o['id'],o) for o in semantic['unassigned_objects'])
        memory = dict(rooms=rooms, objects=objects,
                      connections={e['id']:e for e in semantic['connections']})
        connections = {e['id']:{**e, **memory['connections'].get(e['id'], {})} for e in public['portals']}
        combined = {**memory, 'connections':{**memory['connections'], **connections}}
        records = []
        for record in combined[COLLECTIONS[kind]].values():
            if record_id is not None and record['id'] != record_id:
                continue
            if room_id is not None and not {'room':record['id']==room_id,
                    'object':record.get('room_id')==room_id,
                    'connection':room_id in record.get('rooms', [])}[kind]:
                continue
            if all(term in json.dumps(record, ensure_ascii=False).casefold() for term in query.casefold().split()):
                records.append(record)
        result = dict(policy=payload['policy'], snapshot_id=payload['snapshot_id'],
                      memory_view_id=payload['memory_view_id'], selected_room_ids=payload['selected_room_ids'],
                      has_more=payload['has_more'], kind=kind, records=records, count=len(records),
                      status=expansion['status'] if expansion else 'ok' if records else 'no_match',
                      semantic_counts=dict(rooms=len(semantic['rooms']),objects=len(objects),
                                           connections=len(memory['connections'])),
                      layout_id=view.store.manifest['layout_id'])
        seen = dict(rooms=set(), objects=set(), connections=set())
        for record in records:
            if kind == 'object':
                seen['objects'].add(record['id'])
            elif kind == 'room':
                if record['id'] in payload['selected_room_ids']:
                    seen['rooms'].add(record['id'])
                seen['objects'].update(record.get('object_ids', []))
            elif record['id'] in memory['connections']:
                seen['connections'].add(record['id'])
        result['semantic_record_ids'] = {k:sorted(v) for k,v in seen.items()}
        if expansion is not None:
            result['added_room_id'] = expansion['added_room_id']
        if state is not None:
            state.audit_memory('query', payload=payload, details=dict(kind=kind, record_id=record_id,
                room_id=room_id, query=query, expand=expand, expansion=expansion,
                expansion_order_before=expansion_order, pose=view.pose,
                returned_record_ids=[r['id'] for r in records]))
        return result

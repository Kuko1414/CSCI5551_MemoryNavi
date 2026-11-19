"""Room memory tools; only querying is currently enabled."""

# from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Literal
# from uuid import uuid4

from agno.tools import Toolkit

from agent.config import PROJECT_DIR, ROOM_MEMORY_LAYOUT, RUNTIME_DIR


COLLECTIONS = {'room': 'rooms', 'object': 'objects', 'connection': 'connections'}


# Writes are temporarily disabled; keep the implementation for later use.
# def _save_record(memory, kind, record, action, before=None):
#     memory[COLLECTIONS[kind]][record['id']] = record
#     path = RUNTIME_DIR / 'room_memory' / f'{ROOM_MEMORY_LAYOUT}.json'
#     path.parent.mkdir(parents=True, exist_ok=True)
#     path.write_text(json.dumps(memory, ensure_ascii=False, indent=2), encoding='utf-8')
#     with path.with_suffix('.jsonl').open('a', encoding='utf-8') as stream:
#         stream.write(json.dumps(dict(action=action, kind=kind, at=record['updated_at'],
#                                      before=before, after=record), ensure_ascii=False) + '\n')


def _load_memory():
    from spatial_memory.snapshot import Snapshot
    from agent.task_state import CURRENT_TASK
    state = CURRENT_TASK.get()
    if state is not None and state.snapshot is not None:
        loaded = state.snapshot
        rooms={rid:{**{k:v for k,v in room.items() if k!='objects'}, 'id':rid} for rid,room in loaded.rooms.items()}
        return dict(layout_id=loaded.manifest['layout_id'], rooms=rooms, objects=loaded.objects,
                    connections={e['id']:e for e in loaded.topology['edges']},
                    source='snapshot:'+loaded.manifest['snapshot_id'],
                    source_snapshot=loaded.manifest['snapshot_id'], public_geometry=loaded.geometry)
    snapshot=Path(os.getenv('ROOM_MEMORY_SNAPSHOT',str(PROJECT_DIR/'memory'/ROOM_MEMORY_LAYOUT/'snapshot_v1')))
    if (snapshot/'CURRENT').exists() or (snapshot/'manifest.json').exists():
        loaded=Snapshot(snapshot)
        if loaded.manifest['schema_version']==2 or os.getenv('ROOM_MEMORY_SNAPSHOT'):
            rooms={rid:{k:v for k,v in room.items() if k!='objects'} for rid,room in loaded.rooms.items()}
            for rid,room in rooms.items():room['id']=rid
            return dict(layout_id=loaded.manifest['layout_id'],rooms=rooms,objects=loaded.objects,
                        connections={e['id']:e for e in loaded.topology['edges']},
                        source='snapshot:'+loaded.manifest['snapshot_id'],source_snapshot=loaded.manifest['snapshot_id'],
                        public_geometry=loaded.geometry)
    path = RUNTIME_DIR / 'room_memory' / f'{ROOM_MEMORY_LAYOUT}.json'
    if path.exists():
        return {**json.loads(path.read_text(encoding='utf-8')), 'source': str(path)}

    memory = dict(layout_id=ROOM_MEMORY_LAYOUT, rooms={}, objects={}, connections={}, source=None)
    snapshot = PROJECT_DIR / 'memory' / ROOM_MEMORY_LAYOUT / 'snapshot_v1'
    if (snapshot / 'CURRENT').exists():
        version = (snapshot / 'CURRENT').read_text(encoding='utf-8').strip()
        root = snapshot / version
        memory['source_snapshot'] = version
        memory['source'] = str(root.relative_to(PROJECT_DIR))
        for path in sorted((root / 'rooms').glob('*.json')):
            room = json.loads(path.read_text(encoding='utf-8'))
            room['id'] = room['room_id']
            for obj in room.pop('objects'):
                memory['objects'][obj['id']] = {**obj, 'room_id': room['id']}
            memory['rooms'][room['id']] = room
        edges = json.loads((root / 'topology.json').read_text(encoding='utf-8'))['edges']
        memory['connections'] = {edge['id']: edge for edge in edges}
    return memory


def _geometry_rooms(geometry):
    """Choose room standpoints from public geometry, independently of any task."""
    import numpy as np

    obstacles = np.asarray(geometry['obstacles'])
    rooms = {}
    for region in geometry['rooms']:
        if geometry.get('schema_version')==2:
            candidates=[p for p in geometry.get('waypoints',[]) if p['room_id']==region['id']]
            point=candidates[0] if candidates else None
            rooms[region['id']]=dict(id=region['id'],label=region['id'],bounds=region['bounds'],
                source='known_geometric_map',objects=[],navigation_target=None if point is None else
                dict(x=point['position'][0],y=point['position'][1],frame_id='map',method=point['method']))
            continue
        x0,y0,x1,y1 = region['bounds']
        x,y = np.meshgrid(np.arange(x0+.125,x1,.25),np.arange(y0+.125,y1,.25))
        points = np.column_stack([x.ravel(),y.ravel()])
        dx = np.maximum(np.maximum(obstacles[:,0]-points[:,0,None],points[:,0,None]-obstacles[:,2]),0.)
        dy = np.maximum(np.maximum(obstacles[:,1]-points[:,1,None],points[:,1,None]-obstacles[:,3]),0.)
        clearance = np.minimum(np.hypot(dx,dy).min(axis=1),
                               np.minimum.reduce([points[:,0]-x0,x1-points[:,0],points[:,1]-y0,y1-points[:,1]]))
        target = points[int(clearance.argmax())].tolist()
        rooms[region['id']] = dict(id=region['id'],label=region['id'],bounds=region['bounds'],
                                  source='known_geometric_map',objects=[],
                                  navigation_target=dict(x=target[0],y=target[1],frame_id='map',
                                                         method='maximum_clearance_grid_0.25m'))
    return rooms


def _combined_records(memory, geometry):
    """Join public geometry and existing semantics by stable room/portal IDs."""
    geometric_rooms = _geometry_rooms(geometry) if geometry else {}
    portals = {p['id']: p for p in geometry.get('portals', [])} if geometry else {}
    connections = {}
    for record_id in dict.fromkeys([*portals, *memory['connections']]):
        geometric = portals.get(record_id)
        semantic = memory['connections'].get(record_id)
        connections[record_id] = {**(semantic or {}), **(geometric or {}),
                                 'geometry': geometric, 'semantic': semantic}
    rooms = {}
    for room_id in dict.fromkeys([*geometric_rooms, *memory['rooms']]):
        geometric = geometric_rooms.get(room_id)
        semantic = memory['rooms'].get(room_id)
        spatial = None if geometric is None else dict(
            bounds=geometric['bounds'], navigation_target=geometric['navigation_target'],
            waypoints=[p for p in geometry.get('waypoints', []) if p['room_id'] == room_id])
        room = {**(semantic or {}), **(geometric or {}),
                'geometry': spatial, 'semantic': semantic,
                'objects': [obj for obj in memory['objects'].values() if obj.get('room_id') == room_id],
                'connections': [edge for edge in connections.values() if room_id in edge.get('rooms', [])]}
        if semantic is not None:
            room['label'] = semantic.get('label', room_id)
            room['source'] = semantic.get('source', 'semantic_memory')
        rooms[room_id] = room
    objects = {}
    for record_id, semantic in memory['objects'].items():
        room = rooms.get(semantic.get('room_id'))
        objects[record_id] = {**semantic, 'room_geometry': room['geometry'] if room else None}
    return dict(rooms=rooms, objects=objects, connections=connections)


class RoomMemoryTools(Toolkit):
    def __init__(self, memory_view=None):
        self.memory_view = memory_view
        super().__init__(name='room_memory', tools=[
            self.query_room_memory,
            # self.add_room_memory,
            # self.update_room_memory,
        ])

    def query_room_memory(
        self,
        kind: Literal['room', 'object', 'connection'] = 'room',
        record_id: str | None = None,
        room_id: str | None = None,
        query: str = '',
        expand: bool = False,
    ) -> dict:
        """Query records in the operator-authorized memory view.

        Always combines public geometric rooms/portals with existing semantic
        JSON by matching IDs in the configured scene. Room geometry contains
        bounds, computed navigation_target and recorded waypoints; semantic
        contains the existing room description, or null when it is unavailable.
        Room results also include recorded objects and touching connections.
        Connections combine geometric portals and recorded semantic edges;
        geometric door coordinates do not establish current passage clearance.
        Object results preserve semantic attributes/evidence and add room_geometry.
        Room navigation_target is a robot standpoint, not an object position or
        task route. Missing object records do not mean the object is absent.

        Query again when selecting the next room/subtask, revisiting a target,
        or when the required record is missing from the current context. Use
        record_id/room_id for that stage instead of relying only on the initial
        room overview. Reuse the result within the same subtask. If semantic
        object counts are zero, use room geometry and current camera observations.
        Query connections when semantic edges or geometry_map.portal_count exist;
        do not repeatedly search collections that have no records in either source.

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
            Research calls use the pinned task view; development calls may reload
            configured files. Previously seen records are not new observations.
            This tool reads existing data without changing files or moving the robot.
        """
        from agent.task_state import CURRENT_TASK
        state = CURRENT_TASK.get()
        view = state.memory_view if state is not None else self.memory_view
        if view is not None:
            return self._query_view(view, kind, record_id, room_id, query, expand, state)
        if state is not None and state.result.policy != 'development':
            return dict(status='memory_view_not_initialized', records=[])
        if expand:
            return dict(status='policy_disallows_expansion', records=[])
        memory = _load_memory()
        counts = {name: len(memory[name]) for name in COLLECTIONS.values()}
        map_path = PROJECT_DIR / 'assets/maps' / f'{ROOM_MEMORY_LAYOUT}.geometry.json'
        geometry = memory.get('public_geometry')
        if geometry is None:
            geometry = json.loads(map_path.read_text(encoding='utf-8')) if map_path.exists() else None
        combined = _combined_records(memory, geometry)
        records = combined[COLLECTIONS[kind]]
        matches = []
        for record in records.values():
            if record_id is not None and record['id'] != record_id:
                continue
            if room_id is not None:
                member = {'room': record['id'] == room_id,
                          'object': record.get('room_id') == room_id,
                          'connection': room_id in record.get('rooms', [])}[kind]
                if not member:
                    continue
            text = json.dumps(record, ensure_ascii=False).casefold()
            if all(term in text for term in query.casefold().split()):
                matches.append(record)
        status = 'geometry_only' if not any(counts.values()) and geometry else (
            'empty_memory' if not any(counts.values()) else 'ok' if matches else 'no_match')
        return dict(layout_id=memory['layout_id'],kind=kind,count=len(matches),records=matches,status=status,
                    records_source='geometry_and_semantic_memory' if geometry and any(counts.values()) else
                                   'known_geometric_map' if geometry else 'semantic_memory',
                    semantic_source=memory['source'],semantic_counts=counts,
                    geometry_map=dict(source=('snapshot:'+memory['source_snapshot']+'/geometry.json') if memory.get('public_geometry') is not None else str(map_path.relative_to(PROJECT_DIR)),
                                      frame_id='map',bounds=geometry.get('bounds'),resolution=geometry.get('resolution'),
                                      map_yaml=f'assets/maps/{ROOM_MEMORY_LAYOUT}.yaml',
                                      room_count=len(geometry['rooms']),portal_count=len(geometry.get('portals', [])),
                                      waypoint_count=len(geometry.get('waypoints', []))) if geometry else None,
                    note='Geometry and semantic records are joined by ID within this scene. '
                         'A null semantic field means there is no semantic record. Objects are never generated from geometry. '
                         'Use room navigation_target with navigate_to(x,y); current motion uses live lidar/Nav2. '
                         'Empty matches do not establish that an object or passage is absent.')

    def _query_view(self, view, kind, record_id, room_id, query, expand, state):
        expansion_order = view.expansion_order() if expand and view.policy == 'selective' else []
        expansion = view.expand() if expand else None
        payload = view.payload()
        semantic = payload['semantic_memory']
        rooms = {r['room_id']: {**r, 'id':r['room_id']} for r in semantic['rooms']}
        objects = {o['id']:o for r in semantic['rooms'] for o in r['objects']}
        objects.update((o['id'],o) for o in semantic['unassigned_objects'])
        memory = dict(rooms=rooms, objects=objects,
                      connections={e['id']:e for e in semantic['connections']})
        combined = _combined_records(memory, payload['public_geometry'])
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
                      semantic_counts={key:len(value) for key,value in memory.items()},
                      layout_id=view.store.manifest['layout_id'])
        seen = dict(rooms=set(), objects=set(), connections=set())
        for record in records:
            if kind == 'object':
                seen['objects'].add(record['id'])
            elif kind == 'room':
                if record.get('semantic') is not None:
                    seen['rooms'].add(record['id'])
                seen['objects'].update(o['id'] for o in record.get('objects', []))
                seen['connections'].update(e['id'] for e in record.get('connections', []) if e.get('semantic') is not None)
            elif record.get('semantic') is not None:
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


    # def add_room_memory(
    #     self,
    #     kind: Literal['room', 'object', 'connection'],
    #     data: dict,
    #     room_id: str | None = None,
    # ) -> dict:
    #     """Add a room, object or connection and return its new ID."""
    #     memory = _load_memory()
    #     now = datetime.now(timezone.utc).isoformat()
    #     record_id = f'{kind}_{uuid4().hex[:12]}'
    #     record = {**data, 'id': record_id, 'created_at': now, 'updated_at': now}
    #     if kind == 'object' and room_id is not None:
    #         record['room_id'] = room_id
    #     _save_record(memory, kind, record, 'add')
    #     return dict(status='added', layout_id=ROOM_MEMORY_LAYOUT, kind=kind, record=record)


    # def update_room_memory(
    #     self,
    #     kind: Literal['room', 'object', 'connection'],
    #     record_id: str,
    #     data: dict,
    #     room_id: str | None = None,
    # ) -> dict:
    #     """Patch an existing record, merging attributes and appending observations."""
    #     memory = _load_memory()
    #     before = memory[COLLECTIONS[kind]][record_id]
    #     record = {**before, **data, 'id': record_id,
    #               'updated_at': datetime.now(timezone.utc).isoformat()}
    #     if kind == 'object' and room_id is not None:
    #         record['room_id'] = room_id
    #     if 'attributes' in data:
    #         record['attributes'] = {**before.get('attributes', {}), **data['attributes']}
    #     if 'observations' in data:
    #         record['observations'] = before.get('observations', []) + data['observations']
    #     _save_record(memory, kind, record, 'update', before)
    #     return dict(status='updated', layout_id=ROOM_MEMORY_LAYOUT, kind=kind, record=record)

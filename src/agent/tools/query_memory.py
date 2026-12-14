"""Search the room records visible under the current memory policy."""

import json
from typing import Literal

from agno.tools import Toolkit


class RoomMemoryTools(Toolkit):
    def __init__(self):
        super().__init__(name="room_memory", tools=[self.query_room_memory])

    def query_room_memory(
        self,
        kind: Literal["room", "object", "connection"] = "room",
        record_id: str | None = None,
        room_id: str | None = None,
        query: str = "",
        expand: bool = False,
    ) -> dict:
        """Look up rooms, objects or connections. Use object IDs with approach_target.

        Args:
            kind: Type of record to retrieve.
            record_id: Specific record ID.
            room_id: Limit results to one room or its connections.
            query: Space-separated words to match in a record.
            expand: Add the next relevant room under selective memory.
        """
        from ..task_state import CURRENT_TASK

        view = CURRENT_TASK.get().memory_view
        expansion = view.expand() if expand else None
        payload = view.payload()
        memory = payload["semantic_memory"]
        geometry = payload["public_geometry"]
        if kind == "room":
            rooms = {rid: dict(id=rid, waypoints=[]) for rid in geometry["rooms"]}
            for room in memory["rooms"]:
                rooms[room["room_id"]].update(
                    label=room["label"],
                    aliases=room.get("aliases", []),
                    object_ids=[obj["id"] for obj in room["objects"]],
                )
            for point in geometry["waypoints"]:
                rooms[point["room_id"]]["waypoints"].append(point)
            records = rooms.values()
        elif kind == "object":
            records = [obj for room in memory["rooms"] for obj in room["objects"]]
        else:
            edges = {edge["id"]: edge for edge in memory["connections"]}
            records = [{**portal, **edges.get(portal["id"], {})} for portal in geometry["portals"]]

        matches = []
        for record in records:
            if record_id and record["id"] != record_id:
                continue
            members = record.get("rooms", [record.get("room_id", record["id"])])
            if room_id and room_id not in members:
                continue
            text = json.dumps(record).casefold()
            if all(word in text for word in query.casefold().split()):
                matches.append(record)
        return dict(
            status=expansion["status"] if expansion else "ok" if matches else "no_match",
            records=matches,
            has_more=payload["has_more"],
            selected_room_ids=payload["selected_room_ids"],
        )

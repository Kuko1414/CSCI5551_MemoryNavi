"""Reloadable immutable room snapshots and explicitly policy-scoped views."""
from __future__ import annotations
import copy,hashlib,json,re
from pathlib import Path

POLICIES=('task_only','complete','selective')


class MemoryStore:
    def __init__(self,root,top_k=1):
        from spatial_memory.snapshot import Snapshot
        loaded=Snapshot(root)
        self.root=loaded.root;self.top_k=top_k
        self.manifest=loaded.manifest;self.rooms=loaded.rooms
        self.topology=loaded.topology;self.objects=loaded.objects

    def ranked_rooms(self,instruction):
        q=instruction.casefold();words=set(re.findall(r'\w+',q));rank=[]
        explicit=[rid for rid,r in self.rooms.items() if r['label'].casefold() in q]
        for rid,room in self.rooms.items():
            if explicit and rid not in explicit:continue
            score=0
            for o in room['objects']:
                names=[o['label'],*o['aliases']]
                matched=max((len(n.split())+3 for n in names if re.search(r'(?<!\w)'+re.escape(n.casefold())+r'(?!\w)',q)),default=0)
                attrs=set(str(v).casefold() for v in o['attributes'].values())
                score=max(score,matched+(2 if attrs&words else 0))
            if score>0:rank.append((-score,rid))
        return [rid for _,rid in sorted(rank)]

    def connections(self,start,targets):
        result={}
        for target in targets:
            queue=[(start,[])];seen={start}
            for room,path in queue:
                if room==target:
                    for edge in path:result[edge['id']]=edge
                    break
                for edge in self.topology['edges']:
                    if room not in edge['rooms']:continue
                    other=next(r for r in edge['rooms'] if r!=room)
                    if other not in seen:seen.add(other);queue.append((other,path+[edge]))
        return [result[k] for k in sorted(result)]

    def query(self,policy,instruction,current_room,offset=0):
        if policy not in POLICIES:raise ValueError('invalid_policy')
        if policy=='task_only':return dict(policy=policy,rooms=[],connections=[],selected_room_ids=[],has_more=False)
        if policy=='complete':ids=sorted(self.rooms);edges=self.topology['edges'];more=False
        else:
            ranked=self.ranked_rooms(instruction);targets=ranked[:self.top_k*(offset+1)]
            ids=sorted(set(([current_room] if current_room in self.rooms else [])+targets))
            edges=self.connections(current_room,targets);more=len(targets)<len(ranked)
        return dict(policy=policy,rooms=[copy.deepcopy(self.rooms[r]) for r in ids],
                    connections=copy.deepcopy(edges),selected_room_ids=ids,has_more=more)


def visible_objects(view):
    return {o['id']:o for r in view['rooms'] for o in r['objects']}

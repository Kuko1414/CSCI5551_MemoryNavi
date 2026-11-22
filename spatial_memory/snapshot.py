"""Versioned JSON and binary snapshots with atomic CURRENT publication."""
from __future__ import annotations
import hashlib,json,os,shutil,tempfile
from pathlib import Path
from .frames import json_bytes,sha256,validate_metadata


def safe_path(root, name):
    root=Path(root).resolve();p=(root/name).resolve()
    if p==root or root not in p.parents: raise ValueError('invalid_snapshot_path')
    return p


def publish_snapshot(root,records,metadata,validate=None,assets=None):
    root=Path(root);versions=root/'versions';versions.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.writing-',dir=versions))
    try:
        hashes={}
        if set(records)&set(assets or {}): raise ValueError('duplicate_asset_name')
        for name,value in sorted(records.items()):
            p=safe_path(stage,name);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(json_bytes(value));hashes[name]=sha256(p)
        for name,source in sorted((assets or {}).items()):
            p=safe_path(stage,name);p.parent.mkdir(parents=True,exist_ok=True)
            if isinstance(source,bytes):p.write_bytes(source)
            else:shutil.copyfile(source,p)
            hashes[name]=sha256(p)
        manifest={**metadata,'files':hashes}
        if manifest.get('schema_version')==2:
            manifest.pop('snapshot_id',None)
            version=hashlib.sha256(json_bytes(manifest)).hexdigest()[:20]
            manifest['snapshot_id']=version
        else:version=hashlib.sha256(json_bytes(manifest)).hexdigest()[:20]
        (stage/'manifest.json').write_bytes(json_bytes(manifest))
        if validate is not None:validate(stage)
        elif manifest.get('schema_version')==2:Snapshot(stage)
        dest=versions/version
        if dest.exists():
            Snapshot(dest);shutil.rmtree(stage)
        else:os.replace(stage,dest)
        fd,tmp=tempfile.mkstemp(prefix='.CURRENT-',dir=root)
        with os.fdopen(fd,'w') as stream:
            stream.write('versions/'+version+'\n');stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,root/'CURRENT')
        return dest
    finally:
        if stage.exists():shutil.rmtree(stage)


class Snapshot:
    def __init__(self,root,snapshot_id=None,*,verify=True):
        root=Path(root).resolve()
        if snapshot_id is not None:root=safe_path(root,'versions/'+snapshot_id)
        elif (root/'CURRENT').exists():root=safe_path(root,(root/'CURRENT').read_text().strip())
        self.root=root;self.manifest=json.loads((root/'manifest.json').read_text())
        version=self.manifest['schema_version']
        if version not in (1,2):raise ValueError('unsupported_snapshot')
        if snapshot_id is not None and self.manifest['snapshot_id'] != snapshot_id:
            raise ValueError('snapshot_identity_mismatch')
        if verify:
            for name,digest in self.manifest['files'].items():
                if sha256(safe_path(root,name))!=digest:raise ValueError('snapshot_hash_mismatch:'+name)
        self.rooms={p.stem:json.loads(p.read_text()) for p in sorted((root/'rooms').glob('*.json'))}
        self.topology=json.loads((root/'topology.json').read_text())
        self.objects={o['id']:o for room in self.rooms.values() for o in room['objects']}
        if len(self.objects)!=sum(len(r['objects']) for r in self.rooms.values()):raise ValueError('duplicate_object_id')
        if (root/'unassigned.json').exists():
            for obj in json.loads((root/'unassigned.json').read_text())['objects']:
                if obj['id'] in self.objects:raise ValueError('duplicate_object_id')
                self.objects[obj['id']]=obj
        if any(rid not in self.rooms for e in self.topology['edges'] for rid in e['rooms']):raise ValueError('unknown_portal_room')
        self.geometry=json.loads((root/'geometry.json').read_text()) if version==2 else None
        if verify and version==2:
            from .schema import validate_record
            validate_record(self.manifest,'manifest')
            actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p!=root/'manifest.json'}
            if actual!=set(self.manifest['files']):raise ValueError('snapshot_file_inventory_mismatch')
            base={k:v for k,v in self.manifest.items() if k!='snapshot_id'}
            if hashlib.sha256(json_bytes(base)).hexdigest()[:20]!=self.manifest['snapshot_id']:raise ValueError('snapshot_identity_mismatch')
            if {r['id'] for r in self.geometry['rooms']}!=set(self.rooms):raise ValueError('geometry_room_mismatch')
            def public_keys(value):
                if isinstance(value,dict):
                    if set(value)&{'label','aliases','objects','source_def','proto_type','node_name','source_rooms'}:raise ValueError('semantic_public_geometry')
                    for child in value.values():public_keys(child)
                elif isinstance(value,list):
                    for child in value:public_keys(child)
            public_keys(self.geometry)
            evidence=json.loads((root/'evidence.json').read_text())['records']
            for record in evidence.values():
                meta=json.loads(safe_path(root,record['frame_path']).read_text())
                validate_metadata(meta)
                validate_record(meta,'frame')
                folder=safe_path(root,record['frame_path']).parent
                for resource in meta['resources'].values():
                    path=(folder/resource['path']).resolve()
                    if path.parent!=folder or sha256(path)!=resource['sha256']:raise ValueError('evidence_resource_mismatch')
                if meta['image_id']!=record['image_id']:raise ValueError('evidence_frame_mismatch')
                if any(oid not in self.objects for oid in record.get('object_ids',[])):raise ValueError('unknown_evidence_object')
            for rid,room in self.rooms.items():
                validate_record(room,'room')
                if room['room_id']!=rid:raise ValueError('room_identity_mismatch')
                if any(eid not in evidence or evidence[eid]['review_status']!='verified' for eid in room['evidence_ids']):raise ValueError('missing_verified_evidence')
                for obj in room['objects']:
                    if obj['room_id']!=rid:raise ValueError('object_room_mismatch')
                    for eid in obj['evidence_ids']:
                        if eid not in evidence or evidence[eid]['review_status']!='verified':raise ValueError('missing_verified_evidence')
            for edge in self.topology['edges']:
                validate_record(edge,'connection')
                if len(edge['rooms'])!=2 or len(set(edge['rooms']))!=2:raise ValueError('invalid_connection')
            for obj in self.objects.values():
                validate_record(obj,'object')
                if any(rel['object_id'] not in self.objects for rel in obj['relations']):raise ValueError('unknown_relation_object')

    def evidence(self,evidence_id):
        record=json.loads((self.root/'evidence.json').read_text())['records'][evidence_id]
        return record,safe_path(self.root,record['frame_path'])

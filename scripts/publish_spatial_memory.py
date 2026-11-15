#!/usr/bin/env python3
"""Publish the collected catalog with explicit evidence review, then package it."""
import argparse,json,sys,tarfile
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from spatial_memory.snapshot import publish_snapshot,Snapshot
from spatial_memory.frames import atomic_json,json_bytes,sha256


def publish(collection,frames,review,output,archive=None):
    collection,frames=Path(collection),Path(frames)
    records={str(p.relative_to(collection/'draft')):json.loads(p.read_text()) for p in (collection/'draft').rglob('*.json')}
    evidence=json.loads((collection/'captured_evidence.json').read_text())['records']
    annotations=json.loads(Path(review).read_text()) if review else {'records':{}}
    all_objects={o['id']:o for name,r in records.items() if name.startswith('rooms/') for o in r['objects']}
    all_objects.update({o['id']:o for o in records['unassigned.json']['objects']})
    for relation in annotations.get('relations',[]):
        if relation['subject'] not in all_objects or relation['object_id'] not in all_objects:raise ValueError('unknown_relation_object')
        if relation['relation'] not in ('near','on'):raise ValueError('unknown_relation')
        all_objects[relation['subject']]['relations'].append({k:v for k,v in relation.items() if k!='subject'})
    assets={}
    for eid,e in evidence.items():
        annotation=annotations['records'].get(eid)
        if annotation:
            if set(annotation)-{'review_status','object_ids','review_method','reviewer','note','pixel_boxes'}:raise ValueError('invalid_review_fields')
            if annotation['review_status'] not in ('verified','not_visible','unverifiable'):raise ValueError('invalid_review_status')
            if any(oid not in all_objects for oid in annotation.get('object_ids',[])):raise ValueError('unknown_review_object')
            e.update(annotation)
        if e['review_status']=='verified':
            room=records[f'rooms/{e["room_id"]}.json'];room['evidence_ids'].append(eid);room['evidence_status']='verified'
            for oid in e['object_ids']:
                all_objects[oid]['evidence_ids'].append(eid);all_objects[oid]['evidence_status']='verified'
        else:e['object_ids']=[]
        for p in (frames/e['image_id']).iterdir():
            assets[f'evidence/images/{e["image_id"]}/{p.name}']=p
    records['evidence.json']={'schema_version':2,'records':evidence}
    for oid,annotation in annotations.get('object_annotations',{}).items():
        if oid not in all_objects:raise ValueError('unknown_annotation_object')
        refs=annotation['evidence_ids']
        if not refs or any(eid not in evidence or evidence[eid]['review_status']!='verified' or oid not in evidence[eid]['object_ids'] for eid in refs):
            raise ValueError('unverified_attribute_source')
        obj=all_objects[oid];obj['attributes'].update(annotation.get('attributes',{}))
        obj['attribute_sources']={key:{'method':'assistant_visual_inspection','evidence_ids':refs} for key in annotation.get('attributes',{})}
    for obj in all_objects.values():
        if not obj['evidence_ids']:
            attempted=any(obj['id'] in e['candidate_object_ids'] for e in evidence.values())
            obj['evidence_status']='pending_visual_review' if attempted else 'no_collision_free_capture_candidate'
    baseline=records['baseline.json']
    meta=dict(schema_version=2,layout_id='complete_apartment',frame_id='map',world_sha256=baseline['world_sha256'],
              map_sha256=baseline['map_sha256'],source='read_only_simulator_export',baseline_file='baseline.json',
              published_at_utc=datetime.now(timezone.utc).isoformat(),
              coverage={'registered_objects':len(all_objects),'regions':len(records['geometry.json']['rooms']),
                        'verified_objects':sum(bool(o['evidence_ids']) for o in all_objects.values()),
                        'verified_rooms':sum(bool(r['evidence_ids']) for n,r in records.items() if n.startswith('rooms/')),
                        'captured_frames':len(evidence),'unassigned_objects':len(records['unassigned.json']['objects'])})
    dest=publish_snapshot(output,records,meta,assets=assets)
    Snapshot(dest)
    public=Path(__file__).resolve().parents[1]/'assets/maps/complete_apartment.public_geometry.json'
    public.write_bytes(json_bytes(records['geometry.json']))
    if archive:
        archive=Path(archive);archive.parent.mkdir(parents=True,exist_ok=True)
        with tarfile.open(archive,'w:gz') as stream:stream.add(dest,arcname=f'versions/{dest.name}')
        atomic_json(archive.with_suffix(archive.suffix+'.json'),{'snapshot_id':dest.name,'sha256':sha256(archive),'archive':archive.name})
    return dest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--collection',required=True);p.add_argument('--frames',required=True)
    p.add_argument('--review');p.add_argument('--output',default='memory/complete_apartment/snapshot_v1');p.add_argument('--archive')
    a=p.parse_args();print(publish(a.collection,a.frames,a.review,a.output,a.archive))

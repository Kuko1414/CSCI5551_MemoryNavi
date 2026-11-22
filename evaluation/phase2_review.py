"""Export only images/tasks for blinded visibility review, then apply human labels."""
import csv
import json
import secrets
import shutil
from pathlib import Path

from spatial_memory.frames import atomic_json
from .phase2_batch import ROOT, load, run_folder, phase_rows, state_of, write_csv
from .scoring_v2 import score_episode
from .run_native import read_truth


def confirmation_path(case, image_id):
    task = next(case.glob('agent_run/agent/task-*'))
    for context_path in sorted((task/'context').glob('*.json')):
        for image in load(context_path)['images']:
            if image['image_id']==image_id and image.get('variant') not in ('selected_region','bbox_on_original'):
                path=task/'images'/(image['sha256']+'.jpg')
                if path.is_file():
                    return path
    raise FileNotFoundError('no archived original confirmation image for '+image_id)


def prepare(root, phase, reference_file):
    package=root/('review-'+phase)
    key_file=root/(phase+'-review-key.private.json')
    if package.exists():
        if key_file.is_file():
            print(package,flush=True)
            return
        raise RuntimeError('an incomplete review export exists at '+str(package))
    answers=load(root/'answers.private.json')['answers']
    tasks={t['id']:t for t in load(root/'tasks.json')['tasks']}
    version=ROOT/'memory/complete_apartment/snapshot_v1/versions'/load(root/'protocol.json')['snapshot_id']
    evidence=load(version/'evidence.json')['records']
    extra=load(reference_file) if reference_file.is_file() else {}
    candidates=[]
    for row in phase_rows(root,phase):
        case=run_folder(root,row)
        state,result,report=state_of(case)
        if state!='finished':
            raise ValueError('finish the phase before exporting its blinded image set')
        if report['evaluation']['reason']!='pending_visibility_review':
            continue
        refs={}
        answer=answers[row['task_id']]
        for oid in answer['acceptable_target_ids']:
            if oid in extra:
                path=ROOT/extra[oid]
            else:
                match=next((evidence[k] for k in answer['evidence_ids']
                            if oid in evidence[k]['object_ids'] and evidence[k]['review_status']=='verified'),None)
                if match is None:
                    raise ValueError('missing reviewer reference for '+oid)
                path=(version/match['frame_path']).parent/'rgb.jpg'
            if not path.is_file():raise FileNotFoundError(path)
            refs[oid]=path
        image_id=result['confirmation_image_id']
        candidates.append((row['run_id'], tasks[row['task_id']]['instruction'], image_id,
                           confirmation_path(case,image_id),refs,case))
    secrets.SystemRandom().shuffle(candidates)
    package.mkdir()
    key={};labels=[];items=[]
    for run_id,instruction,image_id,original,refs,case in candidates:
        code=secrets.token_hex(5)
        dest=package/code;dest.mkdir()
        shutil.copyfile(original,dest/'confirmation.jpg')
        choices={}
        for i,(oid,path) in enumerate(sorted(refs.items()),1):
            name='reference_'+str(i);choices[name]=oid
            shutil.copyfile(path,dest/(name+'.jpg'))
        key[code]=dict(run_id=run_id,case=str(case.relative_to(root)),image_id=image_id,choices=choices)
        items.append(dict(item=code,instruction=instruction,reference_options=list(choices)))
        labels.append(dict(item=code,verdict='',reference='',reviewer='',second_verdict='',
                           second_reference='',second_reviewer='',note=''))
    atomic_json(package/'tasks.json',items)
    if labels:write_csv(package/'labels.csv',labels)
    else:(package/'labels.csv').write_text('item,verdict,reference,reviewer,second_verdict,second_reference,second_reviewer,note\n')
    (package/'instructions.txt').write_text(
        'Open tasks.json and compare each confirmation.jpg with the listed reference images.\n'
        'Fill labels.csv with your reviewer ID and visible_correct (select a reference), wrong_target, or uncertain.\n'
        'A second reviewer resolves uncertain rows as visible_correct, wrong_target or unverifiable.\n'
        'Keep blank any item that has not been assessed. Return the labels CSV to the operator.\n')
    atomic_json(key_file,key)
    print(f'{len(labels)} blinded candidates in {package}',flush=True)


def grade(root,phase,labels_path):
    key=load(root/(phase+'-review-key.private.json'))
    answers=load(root/'answers.private.json')['answers']
    seen=set()
    with labels_path.open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            row={k:(v or '').strip() for k,v in row.items()}
            code=row['item'];entry=key[code]
            if code in seen:raise ValueError('duplicate review item '+code)
            seen.add(code)
            verdict,choice=row['verdict'],row['reference']
            if not verdict:continue
            if not row['reviewer']:raise ValueError('missing human reviewer ID')
            if verdict in ('uncertain','unverifiable'):
                verdict,choice=row['second_verdict'],row['second_reference']
                if not verdict:continue
                if not row['second_reviewer'] or row['second_reviewer']==row['reviewer']:
                    raise ValueError('uncertain item needs a different second reviewer')
            if verdict not in ('visible_correct','wrong_target','unverifiable'):
                raise ValueError('invalid human verdict '+verdict)
            oid=entry['choices'][choice] if verdict=='visible_correct' else None
            case=root/entry['case'];report=load(case/'report.json')
            visibility=dict(status=verdict,object_id=oid,image_id=entry['image_id'])
            result=score_episode(report['result'],read_truth(case),answers[report['task']['id']]['acceptable_target_ids'],visibility)
            scored=dict(item=code,submitted_label=row,visibility=visibility,evaluation=result)
            destination=case/'human_score.json'
            if destination.exists() and load(destination)!=scored:
                raise ValueError('a different human score already exists for '+code)
            atomic_json(destination,scored)

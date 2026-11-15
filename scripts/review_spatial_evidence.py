#!/usr/bin/env python3
"""Create labeled contact sheets for manual review; originals stay unchanged."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cv2
import numpy as np


def main():
    p=argparse.ArgumentParser();p.add_argument('--collection',required=True);p.add_argument('--frames',required=True);a=p.parse_args()
    root=Path(a.collection);frames=Path(a.frames);out=root/'review_sheets';out.mkdir(exist_ok=True)
    records=json.loads((root/'captured_evidence.json').read_text())['records'];index={}
    objects={o['id']:o for f in (root/'draft/rooms').glob('*.json') for o in json.loads(f.read_text())['objects']}
    for room in range(8):
        for kind in ('room_context','object_candidate'):
            rows=[(eid,e) for eid,e in records.items() if e['room_id']==f'r{room}' and e['capture_kind']==kind]
            for page in range(0,len(rows),12):
                batch=rows[page:page+12];tiles=[]
                for eid,e in batch:
                    image=cv2.imread(str(frames/e['image_id']/'rgb.jpg'))
                    tile=np.zeros((272,320,3),np.uint8);tile[32:]=cv2.resize(image,(320,240))
                    names=[objects[oid]['source']['proto_type'] for oid in e['candidate_object_ids']]
                    title=eid+' '+','.join(names)
                    cv2.putText(tile,title,(4,22),cv2.FONT_HERSHEY_SIMPLEX,.5,(255,255,255),1)
                    tiles.append(tile)
                while len(tiles)%3:tiles.append(np.zeros_like(tiles[0]))
                sheet=np.vstack([np.hstack(tiles[i:i+3]) for i in range(0,len(tiles),3)])
                name=f'r{room}_{kind}_{page//12}.jpg';cv2.imwrite(str(out/name),sheet)
                index[name]=[eid for eid,_ in batch]
    (out/'index.json').write_text(json.dumps(index,indent=2)+'\n');print(json.dumps(index))


if __name__=='__main__':main()

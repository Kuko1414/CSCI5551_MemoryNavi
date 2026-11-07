"""Publish complete immutable JSON snapshots before atomically replacing CURRENT."""
from __future__ import annotations
import hashlib,json,os,shutil,tempfile
from pathlib import Path


def publish_snapshot(root,records,metadata,validate=None):
    root=Path(root);versions=root/'versions';versions.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.writing-',dir=versions))
    try:
        hashes={}
        for name,value in sorted(records.items()):
            relative=Path(name)
            if relative.is_absolute() or '..' in relative.parts:raise ValueError('invalid_snapshot_path')
            p=stage/relative;p.parent.mkdir(parents=True,exist_ok=True)
            raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode();p.write_bytes(raw)
            hashes[name]=hashlib.sha256(raw).hexdigest()
        manifest=dict(metadata,files=hashes)
        raw=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
        (stage/'manifest.json').write_bytes(raw)
        if validate is not None:validate(stage)
        version=hashlib.sha256(raw).hexdigest()[:20];dest=versions/version
        if dest.exists():shutil.rmtree(stage)
        else:os.replace(stage,dest)
        fd,tmp=tempfile.mkstemp(prefix='.CURRENT-',dir=root)
        with os.fdopen(fd,'w') as stream:
            stream.write('versions/'+version+'\n');stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,root/'CURRENT')
        return dest
    finally:
        if stage.exists():shutil.rmtree(stage)

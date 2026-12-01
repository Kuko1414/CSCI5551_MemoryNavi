#!/usr/bin/env python3
"""Inspect or install a checksum-verified snapshot artifact."""
import argparse,json,os,sys,tarfile,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from spatial_memory.snapshot import Snapshot,safe_path
from spatial_memory.frames import sha256


def install(archive,checksum,root):
    if sha256(archive)!=checksum:raise ValueError('archive_hash_mismatch')
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.install-',dir=root) as tmp:
        with tarfile.open(archive,'r:gz') as stream:
            for member in stream.getmembers():
                safe_path(tmp,member.name)
                if not (member.isfile() or member.isdir()):raise ValueError('unsupported_archive_member')
            stream.extractall(tmp)
        versions=list((Path(tmp)/'versions').iterdir())
        if len(versions)!=1:raise ValueError('archive_requires_one_version')
        loaded=Snapshot(versions[0]);version=loaded.manifest['snapshot_id']
        if version!=versions[0].name:raise ValueError('archive_identity_mismatch')
        dest=root/'versions'/version;dest.parent.mkdir(exist_ok=True)
        # A Git checkout already contains this version's JSON, but not its images.
        if dest.exists():
            files = [Path(name) for name in loaded.manifest['files']] + [Path('manifest.json')]
            existing = {p.relative_to(dest) for p in dest.rglob('*') if p.is_file()}
            if existing.difference(files):
                raise ValueError('snapshot_file_inventory_mismatch')
            for name in files:
                target = safe_path(dest, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(versions[0] / name, target)
        else:
            os.replace(versions[0], dest)
        fd,pointer=tempfile.mkstemp(prefix='.CURRENT-',dir=root)
        with os.fdopen(fd,'w') as f:f.write('versions/'+version+'\n');f.flush();os.fsync(f.fileno())
        os.replace(pointer,root/'CURRENT')
    return Snapshot(root, snapshot_id=version, verify=False)


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    inspect=sub.add_parser('inspect');inspect.add_argument('root')
    load=sub.add_parser('install');load.add_argument('archive');load.add_argument('--sha256',required=True);load.add_argument('--root',required=True)
    a=p.parse_args();s=Snapshot(a.root) if a.command=='inspect' else install(a.archive,a.sha256,a.root)
    print(json.dumps({'snapshot_id':s.manifest['snapshot_id'],'rooms':len(s.rooms),'objects':len(s.objects),
                      'connections':len(s.topology['edges']),'coverage':s.manifest.get('coverage')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()

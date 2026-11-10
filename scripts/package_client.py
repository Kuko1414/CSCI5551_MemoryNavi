#!/usr/bin/env python3
"""Build/check the handoff bundle from a fixed list of public source files."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / '.runtime/team_api/qwen-client.zip'
FILES = {
    'README.md': 'docs/CLIENT_USAGE.md',
    '.gitignore': 'clients/.gitignore',
    '.env.example': '.env.example',
    'pyproject.toml': 'pyproject.toml',
    'uv.lock': 'uv.lock',
    '.python-version': '.python-version',
    'clients/__init__.py': 'clients/__init__.py',
    'clients/qwen_client.py': 'clients/qwen_client.py',
    'clients/tests/test_client.py': 'clients/tests/test_client.py',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    contents = {name: (ROOT / source).read_bytes() for name, source in FILES.items()}
    manifest = {'files': {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}}
    contents['MANIFEST.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    if not args.check:
        BUNDLE.parent.mkdir(parents=True, exist_ok=True)
        temporary = BUNDLE.with_suffix('.tmp')
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                archive.writestr(name, data)
        temporary.replace(BUNDLE)
    with zipfile.ZipFile(BUNDLE) as archive:
        assert archive.testzip() is None, 'Bundle CRC check failed'
        assert set(archive.namelist()) == set(contents), 'Unexpected or missing bundle files'
        for name, data in contents.items():
            assert archive.read(name) == data, f'Stale bundle file: {name}'
    print('Bundle verified:', BUNDLE)
    print('SHA256:', hashlib.sha256(BUNDLE.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()

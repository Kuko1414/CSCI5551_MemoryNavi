"""Protect the world and map used by the apartment memory snapshot."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_research_world_and_map_match_snapshot():
    source = json.loads((ROOT / 'assets/sources.json').read_text())['agent_apartment']
    snapshot = ROOT / 'memory/complete_apartment/snapshot_v1'
    version = snapshot / (snapshot / 'CURRENT').read_text().strip()
    manifest = json.loads((version / 'manifest.json').read_text())
    world_hash = hashlib.sha256((ROOT / source['runtime_world']).read_bytes()).hexdigest()
    assert world_hash == manifest['world_sha256'] == source['world_sha256']
    baseline = json.loads((version / 'baseline.json').read_text())
    assert hashlib.sha256((ROOT / 'assets/maps/complete_apartment.pgm').read_bytes()).hexdigest() == baseline['map_sha256']

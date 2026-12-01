"""Validate v2 snapshot records using the bundled JSON Schema."""
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator


@lru_cache(maxsize=1)
def validators():
    definitions = json.loads(Path(__file__).with_name('schema.json').read_text())['$defs']
    return {
        kind: Draft202012Validator({'$ref': f'#/$defs/{kind}', '$defs': definitions})
        for kind in definitions
    }


def validate_record(record, kind):
    validators()[kind].validate(record)

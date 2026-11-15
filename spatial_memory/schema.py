"""Machine-readable interchange checks for schema v2 records."""
import json
from pathlib import Path


def validate_record(record,kind):
    from jsonschema import Draft202012Validator
    schema=json.loads(Path(__file__).with_name('schema.json').read_text())
    Draft202012Validator({'$ref':f'#/$defs/{kind}','$defs':schema['$defs']}).validate(record)

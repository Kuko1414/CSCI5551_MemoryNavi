#!/usr/bin/env python3
"""Real API smoke checks; these do not measure navigation success or general IQ."""
from __future__ import annotations

import argparse
import base64
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--long-context', action='store_true')
    args = parser.parse_args()
    config = json.loads((ROOT / 'configs/qwen36_spark.json').read_text())
    url = config['endpoint']
    out = ROOT / 'results/model_validation' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    session = requests.Session()
    session.trust_env = False
    models = session.get(url + '/models', timeout=10)
    models.raise_for_status()
    records = models.json()
    (out / 'models.json').write_text(json.dumps(records, indent=2))
    identity = next(m for m in records['data'] if m['id'] == 'qwen3.6-35b-a3b')
    assert identity['max_model_len'] == 262144
    checks = []

    def call(name, messages, *, thinking=False, tokens=256, json_mode=True, extra=None, timeout=120):
        payload = dict(model=identity['id'], messages=messages, temperature=0,
                       max_tokens=tokens, chat_template_kwargs={'enable_thinking': thinking})
        if json_mode:
            payload['response_format'] = {'type': 'json_object'}
        payload.update(extra or {})
        start = time.monotonic()
        response = session.post(url + '/chat/completions', json=payload, timeout=timeout)
        elapsed = time.monotonic() - start
        if not response.ok:
            (out / (name + '_error.txt')).write_text(response.text)
        response.raise_for_status()
        body = response.json()
        (out / (name + '.json')).write_text(json.dumps({'wall_seconds': elapsed, 'response': body}, indent=2))
        assert body['choices'][0]['finish_reason'] != 'length', name + ': truncated'
        print(name, round(elapsed, 3), body.get('usage'), flush=True)
        return body, elapsed

    if not args.long_context:
        body, elapsed = call('json_selection', [{'role': 'user', 'content':
            'Return JSON with object_id only. Find the small blue mug in the kitchen. '
            'Objects: k1 kitchen large blue mug; k2 kitchen small blue mug; '
            'b1 bedroom small blue mug; k3 kitchen small red mug.'}])
        assert json.loads(body['choices'][0]['message']['content']) == {'object_id': 'k2'}
        checks.append({'name': 'json_selection', 'pass': True, 'wall_seconds': elapsed})

        body, elapsed = call('reasoning', [{'role': 'user', 'content':
            'Three rooms have a one-way route A -> B -> C. A separate door connects A -> C '
            'but is locked. Starting in A, list the shortest usable room sequence ending '
            'in C. Return JSON with path as a list of room names.'}], thinking=True, tokens=2048)
        message = body['choices'][0]['message']
        assert json.loads(message['content'])['path'] == ['A', 'B', 'C']
        checks.append({'name': 'reasoning', 'pass': True, 'wall_seconds': elapsed,
                       'reasoning_present': bool(message.get('reasoning') or message.get('reasoning_content'))})

        image = ROOT / 'results/runs/smoke_b_selective_tv_v1/observation_01.jpg'
        image_data = base64.b64encode(image.read_bytes()).decode()
        body, elapsed = call('webots_image', [{'role': 'user', 'content': [
            {'type': 'text', 'text': 'Identify the large object directly in front of the camera. '
             'Choose category from television, plant, refrigerator, bed. Return exactly '
             '{"category":"chosen_category","bbox":[x0,y0,x1,y1]}. '
             'Use integer coordinates normalized to 0..1000 and exactly these two keys.'},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + image_data}}
        ]}])
        obj = json.loads(body['choices'][0]['message']['content'])
        assert obj['category'] == 'television', obj
        box = obj['bbox']
        assert len(box) == 4 and all(isinstance(x, int) and 0 <= x <= 1000 for x in box)
        assert box[0] < box[2] and box[1] < box[3]
        checks.append({'name': 'webots_image', 'pass': True, 'wall_seconds': elapsed,
                       'bbox': box, 'scope': 'category and bbox format; not physical arrival'})

        body, elapsed = call('tool_call', [{'role': 'user', 'content':
            'Use navigate to go to object k2.'}], json_mode=False, extra={
                'tools': [{'type': 'function', 'function': {'name': 'navigate',
                    'description': 'Navigate to an authorized object.',
                    'parameters': {'type': 'object', 'properties': {'object_id': {'type': 'string'}},
                                   'required': ['object_id'], 'additionalProperties': False}}}],
                'tool_choice': 'required'})
        tool = body['choices'][0]['message']['tool_calls'][0]['function']
        assert tool['name'] == 'navigate' and json.loads(tool['arguments']) == {'object_id': 'k2'}
        checks.append({'name': 'tool_call', 'pass': True, 'wall_seconds': elapsed})
    else:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(config['model_path'], local_files_only=True)
        token_count = 261888
        filler = tokenizer.encode(' room', add_special_tokens=False)
        assert len(filler) == 1
        rendered = tokenizer.apply_chat_template([{'role': 'user', 'content':
            'Read this long room log. Find its unique secret key. Ignore repeated filler.\n'
            '<INSERT_ROOM_LOG>\nReply only with the secret key.'}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False)
        before, after = rendered.split('<INSERT_ROOM_LOG>')
        prefix = tokenizer.encode(before, add_special_tokens=False)
        needle = tokenizer.encode('\nThe unique secret key is AMBER-PINE-7421.\n', add_special_tokens=False)
        tail = tokenizer.encode(after, add_special_tokens=False)
        n = token_count - len(prefix) - len(needle) - len(tail)
        prompt = prefix + filler * (n // 2) + needle + filler * (n - n // 2) + tail
        start = time.monotonic()
        response = session.post(url + '/completions', json={
            'model': identity['id'], 'prompt': prompt, 'temperature': 0, 'max_tokens': 128,
        }, timeout=900)
        elapsed = time.monotonic() - start
        if not response.ok:
            (out / 'long_context_error.txt').write_text(response.text)
        response.raise_for_status()
        body = response.json()
        (out / 'long_context.json').write_text(json.dumps({'wall_seconds': elapsed, 'response': body}, indent=2))
        assert body['usage']['prompt_tokens'] == token_count, body['usage']
        assert body['choices'][0]['finish_reason'] != 'length'
        recall = 'AMBER-PINE-7421' in body['choices'][0]['text']
        checks.append({'name': 'long_context_capacity', 'pass': True,
                       'prompt_tokens': token_count, 'wall_seconds': elapsed, 'needle_recall': recall,
                       'scope': 'synthetic capacity smoke; not long-context benchmark'})
        print('long_context_capacity', checks[-1], flush=True)
        assert recall, 'Near-limit request completed, but synthetic key recall failed.'
    (out / 'summary.json').write_text(json.dumps({'checks': checks, 'formal_experiment': False}, indent=2) + '\n')
    print('PASS', out, flush=True)


if __name__ == '__main__':
    main()

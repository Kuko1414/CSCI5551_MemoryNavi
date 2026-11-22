"""Bind a formal Spark run to its shared decoding settings and paired seed."""
import hashlib
import json
import os
from pathlib import Path


def derive_seed(task_id, repeat, master_seed=5551):
    """Same task and repeat across policies produce the same 31-bit seed."""
    block = f'{master_seed}/{task_id}/{repeat}'.encode('utf-8')
    return int.from_bytes(hashlib.sha256(block).digest()[:4], 'big') & 0x7fffffff


def formal_request_profile(policy, snapshot_id, model, endpoint):
    """The batch runner supplies these variables only to the formal worker."""
    path = os.getenv('ROOM_MEMORY_PHASE2_PROFILE')
    if not path:
        return None
    source = Path(path).read_bytes()
    profile = json.loads(source)
    if policy not in ('task_only', 'complete', 'selective') or snapshot_id != profile['snapshot_id']:
        raise ValueError('formal_profile_task_or_snapshot_mismatch')
    if model != profile['served_model'] or endpoint.rstrip('/') != profile['endpoint']:
        raise ValueError('formal_model_or_endpoint_mismatch')
    salt = os.environ['ROOM_MEMORY_CACHE_SALT']
    if not salt:
        raise ValueError('empty_run_cache_salt')
    return dict(profile_id=profile['profile_id'],
                profile_sha256=hashlib.sha256(source).hexdigest(),
                endpoint=profile['endpoint'], model=model, snapshot_id=snapshot_id,
                temperature=profile['temperature'], top_p=profile['top_p'],
                seed=int(os.environ['ROOM_MEMORY_TRIAL_SEED']),
                extra_body=dict(top_k=profile['top_k'], cache_salt=salt,
                                chat_template_kwargs={'enable_thinking':profile['enable_thinking']}))

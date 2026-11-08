"""Remote authentication must not weaken the model or endpoint boundaries."""
import json
from pathlib import Path

import pytest

from room_memory.model import ModelClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config(monkeypatch):
    monkeypatch.delenv('QWEN_BASE_URL', raising=False)
    monkeypatch.delenv('QWEN_API_KEY', raising=False)
    profiles = json.loads((ROOT / 'configs/models.json').read_text())
    allowlist = json.loads((ROOT / 'configs/model_allowlist.json').read_text())
    return profiles['qwen36_35b'], allowlist


def test_remote_key_required(config, monkeypatch):
    profile, allowlist = config
    monkeypatch.setenv('QWEN_BASE_URL', profile['allowed_remote_endpoints'][0])
    with pytest.raises(ValueError, match='remote_api_key_required'):
        ModelClient(profile, allowlist)


def test_remote_resolves_without_recording_secret(config, monkeypatch):
    profile, allowlist = config
    endpoint = profile['allowed_remote_endpoints'][0]
    monkeypatch.setenv('QWEN_BASE_URL', endpoint + '/')
    monkeypatch.setenv('QWEN_API_KEY', 'test-only-secret')
    client = ModelClient(profile, allowlist)
    assert client.profile['endpoint'] == endpoint
    assert client.session.headers['Authorization'] == 'Bearer test-only-secret'
    assert 'test-only-secret' not in json.dumps(client.profile)
    assert profile['endpoint'] == 'http://127.0.0.1:8011/v1'


@pytest.mark.parametrize('endpoint', ['https://example.org/v1', 'http://localhost:8011@example.org/v1'])
def test_unconfigured_destination_rejected(config, monkeypatch, endpoint):
    monkeypatch.setenv('QWEN_BASE_URL', endpoint)
    monkeypatch.setenv('QWEN_API_KEY', 'test-only-secret')
    with pytest.raises(ValueError, match='trusted_endpoint_required'):
        ModelClient(*config)


def test_local_stays_usable_without_secret(config):
    client = ModelClient(*config)
    assert client.profile['endpoint'] == 'http://127.0.0.1:8011/v1'
    assert 'Authorization' not in client.session.headers

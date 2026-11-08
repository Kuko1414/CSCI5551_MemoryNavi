"""Regression cases found while rehearsing the teammate handoff."""
import json

import pytest
import requests

from clients.qwen_client import QwenClient, QwenClientError


class Response:
    def __init__(self, lines=(), status=200, body=None):
        self.lines = lines
        self.status_code = status
        self.body = body
        self.reason = 'test response'
        self.closed = False

    def iter_lines(self, **kwargs):
        yield from self.lines

    def json(self):
        return self.body

    def close(self):
        self.closed = True


@pytest.fixture
def client_factory(tmp_path, monkeypatch):
    for name in ['QWEN_BASE_URL', 'QWEN_API_KEY', 'QWEN_MODEL', 'QWEN_TIMEOUT_SECONDS']:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / '.env'
    path.write_text('QWEN_BASE_URL=http://127.0.0.1:8012/v1\nQWEN_API_KEY=test-private-key\n')

    def factory(response=None, text=None):
        if text is not None:
            path.write_text(text)
        client = QwenClient(path)
        if response is not None:
            monkeypatch.setattr(client.session, 'request', lambda *a, **k: response)
        return client
    return factory


def test_unfilled_setting_is_actionable(client_factory):
    with pytest.raises(QwenClientError, match='Set QWEN_BASE_URL'):
        client_factory(text='QWEN_BASE_URL\nQWEN_API_KEY=test-private-key\n')


@pytest.mark.parametrize('value', ['0', '-1', 'nan', 'invalid'])
def test_invalid_timeout_rejected(client_factory, monkeypatch, value):
    monkeypatch.setenv('QWEN_TIMEOUT_SECONDS', value)
    with pytest.raises(QwenClientError, match='QWEN_TIMEOUT_SECONDS'):
        client_factory()


def test_stream_cut_short_is_failure(client_factory):
    response = Response([b'data: {"choices":[{"delta":{"content":"partial"}}]}', b''])
    with client_factory(response) as client:
        stream = client.chat([], stream=True)
        assert next(stream)['choices'][0]['delta']['content'] == 'partial'
        with pytest.raises(QwenClientError, match='Incomplete stream'):
            next(stream)
    assert response.closed


def test_cancel_before_first_event_closes_connection(client_factory):
    response = Response([b'data: [DONE]', b''])
    with client_factory(response) as client:
        stream = client.chat([], stream=True)
        stream.close()
        assert response.closed
        assert list(stream) == []


def test_client_exit_closes_unconsumed_stream(client_factory):
    response = Response([b'data: [DONE]', b''])
    with client_factory(response) as client:
        client.chat([], stream=True)
    assert response.closed


def test_sse_error_is_failure_and_redacted(client_factory):
    response = Response([b'data: {"error":{"message":"bad test-private-key"}}', b''])
    with client_factory(response) as client:
        with pytest.raises(QwenClientError, match='API stream error') as caught:
            list(client.chat([], stream=True))
    assert 'test-private-key' not in str(caught.value)
    assert response.closed


def test_complete_multiline_sse_and_usage(client_factory):
    response = Response([b': keepalive', b'', b'data: {"choices":',
                         b'data: [{"delta":{"content":"ok"}}]}', b'',
                         b'data: {"usage":{"completion_tokens":1}}', b'', b'data: [DONE]'])
    with client_factory(response) as client:
        events = list(client.chat([], stream=True))
    assert events[0]['choices'][0]['delta']['content'] == 'ok'
    assert events[1]['usage']['completion_tokens'] == 1
    assert response.closed


def test_http_failure_preserves_detail_and_closes(client_factory):
    response = Response(status=404, body={'error': {'message': 'Unknown model; test-private-key'}})
    with client_factory(response) as client:
        with pytest.raises(QwenClientError, match='Unknown model') as caught:
            client.chat([])
    assert 'HTTP 404' in str(caught.value)
    assert 'test-private-key' not in str(caught.value)
    assert response.closed


def test_zero_output_limit_is_not_silently_defaulted(client_factory):
    with client_factory() as client:
        with pytest.raises(QwenClientError, match='max_tokens'):
            client.chat([], max_tokens=0)


def test_network_failure_has_connection_guidance(client_factory, monkeypatch):
    with client_factory() as client:
        def offline(*args, **kwargs):
            raise requests.ConnectionError('test')
        monkeypatch.setattr(client.session, 'request', offline)
        with pytest.raises(QwenClientError, match='Tailscale'):
            client.models()

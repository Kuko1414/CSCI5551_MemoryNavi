"""OpenAI-compatible Qwen text/image client, configured by workspace .env."""
from __future__ import annotations

import argparse
import base64
import json
import math
import mimetypes
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from dotenv import dotenv_values
import requests


class QwenClientError(RuntimeError):
    """A configuration, transport, or protocol error safe to display to a user."""


class QwenStream:
    """Closable SSE iterator; closing works even before the first iteration."""
    def __init__(self, response, redact, on_close):
        self.response = response
        self.redact = redact
        self.on_close = on_close
        self.closed = False
        self._iterator = self._events()

    def __iter__(self):
        return self

    def __next__(self):
        if self.closed:
            raise StopIteration
        return next(self._iterator)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _finish(self):
        if not self.closed:
            self.closed = True
            try:
                self.response.close()
            finally:
                self.on_close(self)

    def close(self):
        try:
            self._iterator.close()
        finally:
            self._finish()

    def _payloads(self):
        data = []
        for line in self.response.iter_lines(chunk_size=1):
            if not line:
                if data:
                    yield b'\n'.join(data)
                    data = []
            elif line.startswith(b'data:'):
                data.append(line[5:].lstrip(b' '))
        if data:
            yield b'\n'.join(data)

    def _events(self):
        try:
            for data in self._payloads():
                if data.strip() == b'[DONE]':
                    return
                try:
                    event = json.loads(data)
                except (ValueError, UnicodeError):
                    raise QwenClientError('API returned an invalid SSE JSON event.') from None
                if not isinstance(event, dict):
                    raise QwenClientError('API returned an invalid SSE event object.')
                if event.get('error'):
                    raise QwenClientError('API stream error: ' + self.redact(error_message(event)))
                yield event
            raise QwenClientError('Incomplete stream: connection ended before [DONE]. Keep the partial output marked as failed.')
        except requests.RequestException:
            raise QwenClientError('Streaming connection interrupted; partial output is incomplete.') from None
        finally:
            self._finish()


def error_message(body):
    error = body.get('error', body) if isinstance(body, dict) else body
    return str(error.get('message', error) if isinstance(error, dict) else error)


class QwenClient:
    def __init__(self, env_file=None):
        path = Path(env_file) if env_file is not None else Path(__file__).resolve().parents[1] / '.env'
        if env_file is not None and not path.is_file():
            raise QwenClientError(f'Environment file does not exist: {path}')
        settings = {**dotenv_values(path), **os.environ}
        self.base_url = str(settings.get('QWEN_BASE_URL') or '').strip().rstrip('/')
        key = str(settings.get('QWEN_API_KEY') or '').strip()
        if not self.base_url or not key or key.startswith('replace-'):
            raise QwenClientError('Set QWEN_BASE_URL and your personal QWEN_API_KEY in .env or the environment.')
        try:
            parsed = urlsplit(self.base_url)
            port = parsed.port
        except ValueError:
            raise QwenClientError('QWEN_BASE_URL is not a valid API URL.') from None
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.path != '/v1'
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or (port is not None and port == 0)):
            raise QwenClientError('QWEN_BASE_URL must be an http(s) API address ending in /v1, without credentials or query parameters.')
        if any(c.isspace() for c in key) or not key.isascii():
            raise QwenClientError('QWEN_API_KEY must be a single ASCII token.')
        self.model = str(settings.get('QWEN_MODEL', 'qwen3.6-35b-a3b') or '').strip()
        if not self.model:
            raise QwenClientError('QWEN_MODEL cannot be empty.')
        try:
            self.timeout = float(settings.get('QWEN_TIMEOUT_SECONDS', '900'))
        except (TypeError, ValueError):
            raise QwenClientError('QWEN_TIMEOUT_SECONDS must be a positive number.') from None
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise QwenClientError('QWEN_TIMEOUT_SECONDS must be a positive finite number.')
        self._key = key
        self._streams = set()
        self._closed = False
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers['Authorization'] = 'Bearer ' + key

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        for stream in tuple(self._streams):
            stream.close()
        self.session.close()
        self._closed = True

    def _redact(self, message):
        return str(message).replace(self._key, '<redacted>')[:400]

    def _request(self, method, suffix, **kwargs):
        if self._closed:
            raise QwenClientError('This QwenClient has been closed.')
        try:
            response = self.session.request(method, self.base_url + suffix, allow_redirects=False, **kwargs)
        except requests.Timeout:
            raise QwenClientError('API timed out. Check whether another experiment is queued, or increase QWEN_TIMEOUT_SECONDS.') from None
        except requests.RequestException:
            raise QwenClientError('Cannot connect to the API. Check the GL.iNet/Tailscale subnet route, QWEN_BASE_URL, and TCP port 8012.') from None
        if not 200 <= response.status_code < 300:
            try:
                try:
                    detail = error_message(response.json())
                except ValueError:
                    detail = response.reason or 'Request failed'
                hint = ' Check your personal API key.' if response.status_code == 401 else ''
                raise QwenClientError(f'HTTP {response.status_code}: {self._redact(detail)}.{hint}')
            finally:
                response.close()
        return response

    @staticmethod
    def _json(response):
        try:
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError('expected object')
            return body
        except ValueError:
            raise QwenClientError('API returned an invalid JSON response.') from None
        finally:
            response.close()

    def models(self):
        return self._json(self._request('GET', '/models', timeout=(5, 20)))

    def chat(self, messages, **options):
        maximum = options.get('max_tokens')
        if maximum is not None and (type(maximum) is not int or maximum <= 0):
            raise QwenClientError('max_tokens must be a positive integer.')
        payload = {'model': self.model, 'messages': messages, **options}
        streaming = bool(payload.get('stream', False))
        response = self._request('POST', '/chat/completions', json=payload,
                                 timeout=(10, self.timeout), stream=streaming)
        if not streaming:
            return self._json(response)
        stream = QwenStream(response, self._redact, self._streams.discard)
        self._streams.add(stream)
        return stream


def positive_int(value):
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError('must be greater than zero')
    return parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--models', action='store_true')
    parser.add_argument('--prompt', default='Return JSON: {"ready": true}')
    parser.add_argument('--image', type=Path)
    parser.add_argument('--thinking', action='store_true')
    parser.add_argument('--stream', action='store_true')
    parser.add_argument('--max-tokens', type=positive_int)
    args = parser.parse_args()
    try:
        with QwenClient(args.env_file) as client:
            if args.models:
                print(json.dumps(client.models(), ensure_ascii=False, indent=2))
                return
            content = [{'type': 'text', 'text': args.prompt}]
            if args.image:
                mime = mimetypes.guess_type(args.image.name)[0]
                if mime not in ('image/jpeg', 'image/png', 'image/webp'):
                    raise QwenClientError('Use a JPEG, PNG, or WebP image.')
                encoded = base64.b64encode(args.image.read_bytes()).decode()
                content.append({'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{encoded}'}})
            response = client.chat([{'role': 'user', 'content': content}], temperature=0,
                                   max_tokens=args.max_tokens if args.max_tokens is not None else (4096 if args.thinking else 512),
                                   chat_template_kwargs={'enable_thinking': args.thinking},
                                   stream=args.stream,
                                   **({'stream_options': {'include_usage': True}} if args.stream else {}))
            if args.stream:
                with response:
                    for event in response:
                        print(json.dumps(event, ensure_ascii=False), flush=True)
            else:
                print(json.dumps(response, ensure_ascii=False, indent=2))
    except (QwenClientError, OSError) as exc:
        print(f'Qwen client error: {exc}', file=sys.stderr)
        raise SystemExit(2) from None
    except KeyboardInterrupt:
        raise SystemExit(130) from None


if __name__ == '__main__':
    main()

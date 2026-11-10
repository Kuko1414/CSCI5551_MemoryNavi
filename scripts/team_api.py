#!/usr/bin/env python3
"""Manage a Tailscale-only authenticated API gateway; never start a second VLM."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'configs/team_api.json'
RUNTIME = ROOT / '.runtime/team_api'


def private_write(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write(value)
    temporary.replace(path)
    path.chmod(0o600)


def inspect(name):
    result = subprocess.run(['docker', 'inspect', name], capture_output=True, text=True)
    if result.returncode:
        return None
    value = json.loads(result.stdout)[0]
    if value['Config'].get('Labels', {}).get('csci5551.workspace') != str(ROOT):
        raise SystemExit('Gateway container is not owned by this workspace.')
    return value


def render(config, keys):
    address = str(ipaddress.IPv4Address(config['bind_address']))
    assert ipaddress.ip_address(address) in ipaddress.ip_network('100.64.0.0/10')
    assert config['upstream'] == 'http://127.0.0.1:8011'
    assert 1024 <= config['port'] <= 65535
    entries = []
    for member, key in keys.items():
        assert re.fullmatch(r'[a-z_]+', member) and re.fullmatch(r'[a-z0-9_]{64,100}', key)
        # Regex matching keeps credentials case-sensitive (plain map strings are not).
        entries.append(f'    "~^Bearer {key}$" {member};')
    return '''worker_processes 1;
error_log /dev/stderr warn;
pid /tmp/nginx.pid;
events { worker_connections 128; }
http {
  map $http_authorization $team_member {
    default "";
''' + '\n'.join(entries) + '''
  }
  log_format team escape=json '{"time":"$time_iso8601","member":"$team_member","method":"$request_method","path":"$uri","status":$status,"seconds":$request_time}';
  access_log /dev/stdout team;
  server {
''' + f'    listen {address}:{config["port"]};\n' + '''    server_name _;
    default_type application/json;
    client_max_body_size 16m;
    client_body_timeout 120s;
    if ($team_member = "") { return 401 '{"error":{"message":"Valid team API key required","type":"authentication_error"}}'; }
    proxy_http_version 1.1;
    proxy_set_header Host 127.0.0.1;
    proxy_set_header Authorization "";
    proxy_set_header Connection "";
    proxy_set_header X-Request-ID $request_id;
    add_header X-Request-ID $request_id always;
    proxy_buffering off;
    proxy_request_buffering off;
    proxy_connect_timeout 5s;
''' + f'    proxy_read_timeout {config["timeout_seconds"]}s;\n    proxy_send_timeout {config["timeout_seconds"]}s;\n    send_timeout {config["timeout_seconds"]}s;\n' + '''    location = /health {
      limit_except GET { deny all; }
      proxy_pass http://127.0.0.1:8011;
    }
    location = /v1/models {
      limit_except GET { deny all; }
      proxy_pass http://127.0.0.1:8011;
    }
    location ~ ^/v1/(chat/completions|completions)$ {
      limit_except POST { deny all; }
      proxy_pass http://127.0.0.1:8011;
    }
    location / { return 404 '{"error":{"message":"Endpoint not exposed"}}'; }
  }
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'stop', 'status', 'rotate'])
    parser.add_argument('--member', choices=['owner', 'teammate'])
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    name = config['container_name']
    info = inspect(name)
    if args.command == 'status':
        print(json.dumps({'container': name, 'running': bool(info and info['State']['Running']),
                          'base_url': f'http://{config["bind_address"]}:{config["port"]}/v1',
                          'credential_files': [str(RUNTIME / 'credentials' / (m + '.env')) for m in config['members']]}, indent=2))
        return
    if args.command == 'stop':
        if info:
            subprocess.run(['docker', 'stop', '--timeout', '10', name], check=True)
        return
    tailnet = json.loads(subprocess.check_output(['tailscale', 'status', '--json']))
    if tailnet['BackendState'] != 'Running' or config['bind_address'] not in tailnet['Self']['TailscaleIPs']:
        raise SystemExit('Configured address is not this machine\'s active Tailscale address.')
    RUNTIME.mkdir(parents=True, exist_ok=True)
    RUNTIME.chmod(0o700)
    credentials = RUNTIME / 'credentials'
    credentials.mkdir(exist_ok=True, mode=0o700)
    token_file = RUNTIME / 'tokens.json'
    keys = json.loads(token_file.read_text()) if token_file.exists() else {
        member: 'csci5551_' + member + '_' + secrets.token_hex(32) for member in config['members']}
    if args.command == 'rotate':
        if not args.member:
            raise SystemExit('rotate requires --member owner or teammate')
        keys[args.member] = 'csci5551_' + args.member + '_' + secrets.token_hex(32)
    private_write(token_file, json.dumps(keys, indent=2) + '\n')
    for member, key in keys.items():
        env = f'QWEN_BASE_URL=http://{config["bind_address"]}:{config["port"]}/v1\nQWEN_API_KEY={key}\nQWEN_MODEL={config["model"]}\nQWEN_TIMEOUT_SECONDS={config["timeout_seconds"]}\n'
        private_write(credentials / (member + '.env'), env)
    private_write(RUNTIME / 'nginx.conf', render(config, keys))
    common = ['--network=host', '-v', f'{RUNTIME}:/etc/team-api:ro']
    subprocess.run(['docker', 'run', '--rm', *common, '--entrypoint', 'nginx', config['image_id'],
                    '-t', '-c', '/etc/team-api/nginx.conf'], check=True)
    if info and info['State']['Running']:
        subprocess.run(['docker', 'exec', name, 'nginx', '-s', 'reload', '-c', '/etc/team-api/nginx.conf'], check=True)
    else:
        with socket.socket() as sock:
            if sock.connect_ex((config['bind_address'], config['port'])) == 0:
                raise SystemExit('Gateway port is occupied by another service.')
        if info:
            subprocess.run(['docker', 'rm', name], check=True)
        subprocess.run(['docker', 'run', '-d', '--name', name, '--restart=unless-stopped', *common,
                        '--label', f'csci5551.workspace={ROOT}', '--entrypoint', 'nginx', config['image_id'],
                        '-c', '/etc/team-api/nginx.conf', '-g', 'daemon off;'], check=True)
    if not (ROOT / '.env').exists():
        shutil.copyfile(credentials / 'owner.env', ROOT / '.env')
        (ROOT / '.env').chmod(0o600)
    if args.command == 'rotate' and args.member == 'owner':
        print('Owner key rotated; refresh any existing .env from credentials/owner.env.')
    endpoint = f'http://{config["bind_address"]}:{config["port"]}/v1/models'
    for _ in range(30):
        try:
            req = Request(endpoint, headers={'Authorization': 'Bearer ' + keys['owner']})
            with build_opener(ProxyHandler({})).open(req, timeout=5) as response:
                models = json.load(response)
            assert any(m['id'] == config['model'] for m in models['data'])
            break
        except Exception:
            time.sleep(.2)
    else:
        raise SystemExit('Gateway created but authenticated model discovery failed.')
    print('Ready:', endpoint.removesuffix('/models'))
    print('Share only the teammate credential file:', credentials / 'teammate.env')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Manage only this workspace's single-request Qwen3.6 Docker service."""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'configs/qwen36_spark.json'
RUNTIME = ROOT / '.runtime/qwen36_deployment'


def inspect(name):
    result = subprocess.run(['docker', 'inspect', name], capture_output=True, text=True)
    if result.returncode:
        return None
    info = json.loads(result.stdout)[0]
    if info['Config'].get('Labels', {}).get('csci5551.workspace') != str(ROOT):
        raise SystemExit('Container belongs to another workspace; refusing to operate on it.')
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'stop', 'status', 'logs'])
    parser.add_argument('--direct', action='store_true', help='Use Docker directly for initial container setup while the systemd service is stopped.')
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    name = config['container_name']
    info = inspect(name)
    unit = 'csci5551-qwen36.service'
    unit_installed = (Path.home() / '.config/systemd/user' / unit).exists()
    if unit_installed and not args.direct and args.command in ('start', 'stop', 'status'):
        result = subprocess.run(['systemctl', '--user', args.command, unit, '--no-pager'])
        if args.command == 'start' and result.returncode == 0:
            print('Model service started; API becomes available after loading:', config['endpoint'])
        raise SystemExit(result.returncode)
    if args.command == 'logs':
        if info is None:
            raise SystemExit('Model container does not exist.')
        subprocess.run(['docker', 'logs', '--tail', '60', name], check=True)
        return
    if args.command == 'status':
        print(json.dumps({'container': name, 'state': info['State'] if info else 'absent',
                          'endpoint': config['endpoint']}, indent=2))
        return
    if args.command == 'stop':
        if info and info['State']['Running']:
            subprocess.run(['docker', 'stop', '--timeout', '15', name], check=True)
        return
    digest = hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    if info and info['State']['Running']:
        if info['Config']['Labels'].get('csci5551.config_sha256') != digest:
            raise SystemExit('Configuration changed; stop the owned model service before starting it.')
        try:
            with urlopen(config['endpoint'].removesuffix('/v1') + '/health', timeout=5):
                print('Already ready:', config['endpoint'])
        except Exception as exc:
            raise SystemExit('Container is running but API readiness is not established.') from exc
        return
    RUNTIME.mkdir(parents=True, exist_ok=True)
    if info:
        with (RUNTIME / f'previous_{time.time_ns()}.log').open('w') as log:
            subprocess.run(['docker', 'logs', name], stdout=log, stderr=log)
        subprocess.run(['docker', 'rm', name], check=True)
    target = urlparse(config['endpoint'])
    if target.hostname != '127.0.0.1':
        raise SystemExit('This service must bind to loopback.')
    with socket.socket() as sock:
        if sock.connect_ex((target.hostname, target.port)) == 0:
            raise SystemExit(f'Port {target.port} is occupied; no other service was changed.')
    env = {
        'NVIDIA_VISIBLE_DEVICES': 'all', 'NVIDIA_DRIVER_CAPABILITIES': 'compute,utility',
        'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
        'HF_HOME': '/cache/hf', 'XDG_CACHE_HOME': '/cache/xdg',
        'VLLM_CACHE_ROOT': '/cache/vllm', 'TORCHINDUCTOR_CACHE_DIR': '/cache/inductor',
        'VLLM_NO_USAGE_STATS': '1', 'OMP_NUM_THREADS': '4',
    }
    cache = RUNTIME / 'container_cache'
    cache.mkdir(exist_ok=True)
    model_mount = '/models/Qwen3.6-35B-A3B-NVFP4'
    command = ['docker', 'run', '-d', '--name', name, '--runtime=nvidia',
               '--network=host', '--ipc=host', '--restart=no',
               '--label', f'csci5551.workspace={ROOT}',
               '--label', f'csci5551.config_sha256={digest}',
               '-v', f'{config["model_path"]}:{model_mount}:ro',
               '-v', f'{cache}:/cache',
               *[item for key, value in env.items() for item in ('-e', f'{key}={value}')],
               config.get('image_id', config['image']), '--model', model_mount, *config['args']]
    (RUNTIME / 'launch.json').write_text(json.dumps({'config': config, 'command': command}, indent=2) + '\n')
    subprocess.run(command, check=True)
    print('Loading model; checking API and host memory headroom...', flush=True)
    deadline = time.monotonic() + 900
    minimum = float('inf')
    ready = False
    try:
        while time.monotonic() < deadline:
            memory = {row.split(':')[0]: int(row.split()[1])
                      for row in Path('/proc/meminfo').read_text().splitlines()}
            available = memory['MemAvailable'] / 1048576
            minimum = min(minimum, available)
            if available < 16:
                raise RuntimeError(f'Startup stopped before host memory exhaustion: {available:.2f} GiB available')
            current = inspect(name)
            if not current or not current['State']['Running']:
                raise RuntimeError('Model container exited; inspect its logs.')
            try:
                with urlopen(config['endpoint'].removesuffix('/v1') + '/health', timeout=1) as r:
                    ready = r.status == 200
            except Exception:
                pass
            if ready:
                break
            time.sleep(1)
        if not ready:
            raise RuntimeError('Model readiness timed out.')
        subprocess.run(['docker', 'update', '--restart', 'no' if unit_installed else 'unless-stopped', name], check=True)
        print('Ready:', config['endpoint'], 'minimum host available GiB:', round(minimum, 2), flush=True)
    finally:
        if not ready:
            subprocess.run(['docker', 'stop', '--timeout', '10', name], check=False)
        (RUNTIME / 'container_startup.json').write_text(json.dumps({
            'ready': ready, 'minimum_host_available_gib': minimum,
            'config_sha256': digest, 'timestamp': time.time()}, indent=2) + '\n')


if __name__ == '__main__':
    main()

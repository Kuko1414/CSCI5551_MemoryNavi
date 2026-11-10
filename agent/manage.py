"""Start, stop, or inspect the local Agno service through uv."""
import argparse
import json
import os
import signal
import subprocess

from .config import HOST, PORT, PROJECT_DIR, RUNTIME_DIR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'stop', 'status'])
    command = parser.parse_args().command
    pid_file = RUNTIME_DIR / 'service.pid'

    if command == 'start':
        process_options = (
            {'creationflags': subprocess.CREATE_NO_WINDOW}
            if os.name == 'nt' else {'start_new_session': True}
        )
        with (RUNTIME_DIR / 'service.stdout.log').open('w') as stdout, \
                (RUNTIME_DIR / 'service.stderr.log').open('w') as stderr:
            process = subprocess.Popen(
                ['uv', 'run', '--locked', 'python', '-m', 'agent.service'],
                cwd=PROJECT_DIR, stdout=stdout, stderr=stderr, **process_options,
            )
        pid_file.write_text(str(process.pid))
        print(json.dumps({'pid': process.pid, 'url': f'http://{HOST}:{PORT}'}))
    elif command == 'stop':
        process_id = int(pid_file.read_text())
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(process_id), '/T', '/F'], check=True)
        else:
            os.killpg(process_id, signal.SIGTERM)
        pid_file.unlink()
    else:
        process_id = int(pid_file.read_text())
        if os.name == 'nt':
            subprocess.run(['tasklist', '/FI', f'PID eq {process_id}'], check=True)
        else:
            subprocess.run(['ps', '-p', str(process_id)], check=True)


if __name__ == '__main__':
    main()

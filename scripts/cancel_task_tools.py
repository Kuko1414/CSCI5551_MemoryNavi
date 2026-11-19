"""Cancel only ROS tool processes registered to one task invocation."""
import json
import os
from pathlib import Path
import signal
import sys


def cancel(token):
    if len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
        raise ValueError('invalid_task_token')
    root = Path('/tmp/memorynavi-tools') / token
    killed = []
    for path in root.glob('*.pid'):
        pid = int(path.stem)
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            killed.append(pid)
        except ProcessLookupError:
            pass
        path.unlink(missing_ok=True)
    return {'status': 'cancelled', 'pids': killed}


if __name__ == '__main__':
    print(json.dumps(cancel(json.load(sys.stdin))))

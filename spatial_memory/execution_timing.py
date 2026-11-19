"""ROS-side execution intervals streamed to the host, independent of Agno."""
from contextlib import contextmanager
from functools import wraps
import json
import os
import sys
import time
from uuid import uuid4


@contextmanager
def execution_phase(client, phase='motion'):
    enabled = os.getenv('MEMORYNAVI_PHASE_EVENTS') == '1'
    operation = uuid4().hex
    def emit(value):
        if enabled:
            print('MEMORYNAVI_PHASE ' + json.dumps(value), file=sys.stderr, flush=True)
    emit(dict(event='phase_start', phase=phase, operation_id=operation))
    start = time.monotonic()
    try:
        yield
    finally:
        emit(dict(event='phase_end', phase=phase, operation_id=operation,
                  execution_seconds=time.monotonic()-start,
                  sim_time=client.get_clock().now().nanoseconds / 1e9))


def measured_motion(function):
    @wraps(function)
    def measured(client, *args, **kwargs):
        with execution_phase(client):
            return function(client, *args, **kwargs)
    return measured

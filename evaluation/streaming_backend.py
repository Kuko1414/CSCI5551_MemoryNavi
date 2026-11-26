from functools import wraps

from agent import runner
from main import print_progress

EXECUTION_KIND = runner.EXECUTION_KIND
MODEL_BASE_ID = runner.MODEL_BASE_ID
RESEARCH_CAPABILITIES = runner.RESEARCH_CAPABILITIES


@wraps(runner.arun_task)
async def arun_task(task, **kwargs):
    return await runner.arun_task(task, stream_event_sink=print_progress, **kwargs)

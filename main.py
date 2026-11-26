"""Execute a MemoryNavi task with prompts, skills, and tools supplied by code."""

import argparse
import json
import sys

from agent import start_task
from agent.definition import default_tools


TASK = "Query the current scene's room memory, summarize known records, then finish with stop(outcome='incomplete', finish=true)."
INSTRUCTIONS = ["Report the task result in Chinese, based on actual tool outputs."]
SKILL_NAMES = ['indoor-exploration']


def print_progress(update):
    event = update['event']
    if event == 'RunContent':
        print(update['content'], end='', file=sys.stderr, flush=True)
    elif event == 'ModelRequestStarted':
        print('\n[model] request started', file=sys.stderr, flush=True)
    elif event.startswith('ToolCall'):
        status = {'ToolCallStarted': 'started', 'ToolCallCompleted': 'completed',
                  'ToolCallError': 'error'}[event]
        print(f"\n[tool] {update['tool_name']} {status}", file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', nargs='?', default=TASK, help='Override the task defined in this script.')
    parser.add_argument('--session-id', help='Session label; only development mode imports database history.')
    parser.add_argument('--run-id')
    parser.add_argument('--snapshot-path')
    parser.add_argument('--snapshot-id')
    parser.add_argument('--artifact-dir')
    parser.add_argument('--no-stream', action='store_true', help='Use the buffered model response.')
    parser.add_argument('--policy', default='development',
                        choices=['development', 'task_only', 'complete', 'selective'])
    parser.add_argument('--max-requests', type=int, default=40)
    parser.add_argument('--wall-seconds', type=float, default=1200.)
    parser.add_argument('--online-seconds', type=float, default=720.)
    args = parser.parse_args()
    result = start_task(
        args.task,
        instructions=INSTRUCTIONS,
        skill_names=SKILL_NAMES,
        tools=default_tools(),
        session_id=args.session_id,
        run_id=args.run_id, snapshot_path=args.snapshot_path, snapshot_id=args.snapshot_id,
        policy=args.policy, artifact_dir=args.artifact_dir,
        stream_event_sink=None if args.no_stream else print_progress,
        limits=dict(max_requests=args.max_requests, wall_seconds=args.wall_seconds,
                    online_seconds=args.online_seconds),
    )
    if not args.no_stream:
        print(file=sys.stderr, flush=True)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

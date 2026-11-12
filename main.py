"""Execute a MemoryNavi task with prompts, skills, and tools supplied by code."""

import argparse

from agent import run_task
from agent.definition import default_tools


TASK = "Query the current scene's room memory and summarize known geometric regions and semantic records."
INSTRUCTIONS = ["Report the task result in Chinese, based on actual tool outputs."]
SKILL_NAMES = ['indoor-exploration']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', nargs='?', default=TASK, help='Override the task defined in this script.')
    parser.add_argument('--session-id', help='Continue an existing session from sessions.db.')
    args = parser.parse_args()
    result = run_task(
        args.task,
        instructions=INSTRUCTIONS,
        skill_names=SKILL_NAMES,
        tools=default_tools(),
        session_id=args.session_id,
    )
    print(result.content)


if __name__ == '__main__':
    main()

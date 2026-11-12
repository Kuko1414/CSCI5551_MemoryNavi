"""Run MemoryNavi tasks or a conversation from the command line."""
import argparse
import asyncio
from uuid import uuid4

from .definition import create_agent
from .tools.publish_velocity import velocity_lifespan


async def run(prompt=None, session_id=None):
    agent = create_agent()
    session_id = session_id or str(uuid4())
    async with velocity_lifespan():
        if prompt is not None:
            await agent.aprint_response(prompt, session_id=session_id, stream=True)
            return

        print(f'Session: {session_id}')
        while True:
            try:
                prompt = input('You> ').strip()
            except EOFError:
                break
            if prompt.lower() in ('exit', 'quit', '/exit', '/quit'):
                break
            if prompt:
                await agent.aprint_response(prompt, session_id=session_id, stream=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt', nargs='?', help='Run one task; omit for an interactive conversation.')
    parser.add_argument('--session-id', help='Continue an existing session from sessions.db.')
    args = parser.parse_args()
    try:
        asyncio.run(run(args.prompt, args.session_id))
    except KeyboardInterrupt:
        print()


if __name__ == '__main__':
    main()

"""Call the same single agent from the command line."""
import argparse
import asyncio

from .definition import agent
from .tools.publish_velocity import velocity_lifespan


async def run(prompt):
    async with velocity_lifespan():
        await agent.aprint_response(prompt, stream=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt', nargs='?', default='Introduce yourself briefly in Chinese.')
    args = parser.parse_args()
    asyncio.run(run(args.prompt))


if __name__ == '__main__':
    main()

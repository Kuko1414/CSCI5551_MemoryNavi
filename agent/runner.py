"""Execute a configured robot task without a chat UI or HTTP service."""

import asyncio
from pathlib import Path
from typing import Sequence

from agno.run.agent import RunOutput

from .definition import create_agent
from .tools.publish_velocity import velocity_lifespan


async def arun_task(
    task: str,
    *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    session_id: str | None = None,
) -> RunOutput:
    agent = create_agent(
        instructions=instructions, skill_paths=skill_paths,
        skill_names=skill_names, tools=tools,
    )
    async with agent.model.get_async_client(), velocity_lifespan():
        return await agent.arun(
            task, session_id=session_id, stream=False, stream_events=False,
        )


def run_task(
    task: str,
    *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = ('indoor-exploration',),
    tools: list | None = None,
    session_id: str | None = None,
) -> RunOutput:
    return asyncio.run(arun_task(
        task, instructions=instructions, skill_paths=skill_paths,
        skill_names=skill_names, tools=tools, session_id=session_id,
    ))

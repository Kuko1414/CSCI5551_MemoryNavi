"""Construct the project's single Agno agent."""

import os
import inspect
from pathlib import Path
from typing import Sequence

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.openai.like import OpenAILike
from agno.skills import LocalSkills, Skills

from .config import AGENT_DIR, RUNTIME_DIR
from .tools.check_occupation import check_occupation
from .tools.approach_target import approach_target
from .tools.get_observation import get_observation
from .tools.navigate_to import navigate_to
from .tools.recover_navigation import recover_navigation
from .tools.pose_projection import pose_projection
from .tools.room_memory import RoomMemoryTools
from .tools.stop import stop, stop_function


def default_tools() -> list:
    return [
        get_observation, approach_target, navigate_to, recover_navigation, stop, pose_projection, check_occupation,
        RoomMemoryTools(),
    ]


def create_agent(
    *,
    instructions: str | Sequence[str] | None = None,
    skill_paths: Sequence[str | Path] | None = None,
    skill_names: Sequence[str] = (),
    tools: list | None = None,
) -> Agent:
    skills = Skills(loaders=[
        LocalSkills(str(path)) for path in (
            skill_paths if skill_paths is not None else [AGENT_DIR / 'skills']
        )
    ])
    prompts = ["You are Robot Agent, the single assistant for the CSCI5551 indoor navigation project."]
    if instructions is not None:
        prompts.extend([instructions] if isinstance(instructions, str) else instructions)
    for name in skill_names:
        skill = skills.get_skill(name)
        prompts.append(f'# Skill: {skill.name}\n\n{skill.instructions}')

    return Agent(
        id="memorynavi",
        name="MemoryNavi",
        model=OpenAILike(
            id=os.environ["QWEN_MODEL"],
            base_url=os.environ["QWEN_BASE_URL"],
            api_key=os.environ["QWEN_API_KEY"],
            request_params={"parallel_tool_calls": False},
            max_completion_tokens=32768,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            stop=["</tool_call>"],
        ),
        instructions=prompts,
        tools=[stop_function(tool) if inspect.unwrap(tool) is stop else tool
               for tool in (default_tools() if tools is None else tools)],
        skills=skills,
        stream=True,
        stream_events=True,
        db=SqliteDb(db_file=str(RUNTIME_DIR / "sessions.db")),
        add_history_to_context=True,
        num_history_runs=4,
        store_media=False,
        telemetry=False,
    )

"""The project's single Agno agent definition."""

import os

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.openai.like import OpenAILike
from agno.skills import LocalSkills, Skills

from .config import AGENT_DIR, RUNTIME_DIR
from .tools.check_occupation import check_occupation
from .tools.get_observation import get_observation
from .tools.navigate_to import navigate_to
from .tools.pose_projection import pose_projection
from .tools.room_memory import RoomMemoryTools
from .tools.stop import stop

agent = Agent(
    id="memorynavi",
    name="MemoryNavi",
    model=OpenAILike(
        id=os.environ["QWEN_MODEL"],
        base_url=os.environ["QWEN_BASE_URL"],
        api_key=os.environ["QWEN_API_KEY"],
        request_params={"parallel_tool_calls": False},
        stop=["</tool_call>"],
    ),
    instructions=[
        "You are Robot Agent, the single assistant for the CSCI5551 indoor navigation project.",
    ],
    tools=[
        get_observation, navigate_to, stop, pose_projection, check_occupation,
        RoomMemoryTools(),
    ],
    skills=Skills(loaders=[LocalSkills(str(AGENT_DIR / 'skills'))]),
    stream=True,
    stream_events=True,
    db=SqliteDb(db_file=str(RUNTIME_DIR / "sessions.db")),
    add_history_to_context=True,
    num_history_runs=4,
    store_media=False,
    telemetry=False,
)

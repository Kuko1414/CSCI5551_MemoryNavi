"""Serve the single agent through Agno AgentOS."""

from agno.os import AgentOS
from starlette.middleware.cors import CORSMiddleware

from .config import HOST, PORT
from .definition import create_agent
from .tools.publish_velocity import velocity_lifespan

agent_os = AgentOS(
    id="memorynavi-os",
    name="MemoryNavi",
    agents=[create_agent()],
    telemetry=False,
    lifespan=velocity_lifespan,
)
app = agent_os.get_app()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://os.agno.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)


if __name__ == "__main__":
    agent_os.serve(app=app, host=HOST, port=PORT, reload=False)

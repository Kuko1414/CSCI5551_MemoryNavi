"""Agent paths and local HTTP service settings."""
import os
from pathlib import Path

from dotenv import load_dotenv


AGENT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = AGENT_DIR.parent
load_dotenv(PROJECT_DIR / '.env')
RUNTIME_DIR = AGENT_DIR / '.runtime'
RUNTIME_DIR.mkdir(exist_ok=True)
HOST = os.getenv('AGNO_HOST', '127.0.0.1')
PORT = int(os.getenv('AGNO_PORT', '7777'))
WSL_DISTRO = os.getenv('ROBOT_WSL_DISTRO', 'Ubuntu-22.04')
ROOM_MEMORY_LAYOUT = os.getenv('ROOM_MEMORY_LAYOUT', 'complete_apartment')

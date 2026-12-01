"""Locations shared by the host agent and its tools."""
from pathlib import Path

from dotenv import load_dotenv

AGENT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = AGENT_DIR.parent
load_dotenv(PROJECT_DIR / '.env')

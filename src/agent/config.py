"""Host paths and settings for one navigation task."""
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_DIR / ".env")

MAX_REQUESTS = 50
TASK_SECONDS = 1200

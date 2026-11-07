import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'ros2_ws/src/room_memory'),str(ROOT/'evaluation')]

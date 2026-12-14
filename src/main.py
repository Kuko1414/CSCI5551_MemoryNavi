"""Run one indoor navigation task and save the robot's chosen camera view."""

import argparse
from datetime import datetime
from pathlib import Path
from shutil import copyfile

from agent import start_task
from spatial_memory.memory import POLICIES

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TASK = (
    "Go to the kitchen, find the refrigerator, take a clear photo, and stop. "
    "Describe one visible feature."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", default=DEFAULT_TASK)
    parser.add_argument("--policy", choices=POLICIES, default="selective")
    args = parser.parse_args()
    print(f"[{args.policy}] {args.task}", flush=True)
    result = start_task(args.task, policy=args.policy)
    print(f"[{result.status}] {result.report}")
    if result.confirmation_image_id:
        frame = ROOT / ".runtime/observations" / result.confirmation_image_id / "rgb.jpg"
        folder = ROOT / "output"
        folder.mkdir(exist_ok=True)
        photo = folder / f"{datetime.now():%Y%m%d-%H%M%S}-{args.policy}.jpg"
        copyfile(frame, photo)
        print(f"Photo saved to {photo.relative_to(ROOT)}")
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

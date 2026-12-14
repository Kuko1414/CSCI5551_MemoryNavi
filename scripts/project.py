"""Run the Webots desktop simulator and the ROS 2 container together."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
INSTANCE = RUNTIME / "webots.id"
CONTAINER_ID = RUNTIME / "docker.id"
APP = "com.cyberbotics.webots"
CONTAINER = os.getenv("ROBOT_DOCKER_CONTAINER", "memorynavi-course")
PORT = 1282


def stop():
    if CONTAINER_ID.exists():
        subprocess.run(["docker", "stop", "-t", "5", CONTAINER_ID.read_text().strip()])
        CONTAINER_ID.unlink(missing_ok=True)
    if INSTANCE.exists():
        instance = INSTANCE.read_text().strip()
        if instance:
            subprocess.run(["flatpak", "kill", instance])
        INSTANCE.unlink()
    shutil.rmtree(RUNTIME / "observations", ignore_errors=True)


def start():
    location = subprocess.check_output(["flatpak", "info", "--show-location", APP], text=True)
    controller = Path(location.strip()) / "files/webots/lib/controller"
    RUNTIME.mkdir(exist_ok=True)
    if INSTANCE.exists() or CONTAINER_ID.exists():
        sys.exit("Run make stop before starting another simulation.")

    env = os.environ.copy()
    if not env.get("DISPLAY"):
        env["DISPLAY"] = ":0"
        env["XAUTHORITY"] = f"/run/user/{os.getuid()}/gdm/Xauthority"
    with INSTANCE.open("w") as handle, (RUNTIME / "webots.log").open("w") as log:
        subprocess.Popen([
            "flatpak", "run", f"--instance-id-fd={handle.fileno()}", "--socket=x11",
            f"--filesystem={ROOT}", APP, "--batch", "--mode=realtime", f"--port={PORT}",
            str(ROOT / "assets/worlds/complete_apartment.wbt"),
        ], env=env, pass_fds=(handle.fileno(),), stdout=log, stderr=log, start_new_session=True)

    subprocess.run([
        "docker", "run", "--rm", "-d", "--init", "--name", CONTAINER, "--network", "host",
        "--cidfile", str(CONTAINER_ID), "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
        "-e", f"WEBOTS_CONTROLLER_URL=tcp://127.0.0.1:{PORT}/room_robot",
        "-v", f"{ROOT}:/project", "-v", f"{controller}:/opt/webots/lib/controller:ro",
        "memorynavi-course:humble", "ros2", "launch", "room_memory_bringup", "navigation.launch.py",
    ], check=True)
    subprocess.run([
        "docker", "exec", CONTAINER, "/usr/local/bin/room-memory-entrypoint",
        "python3", "-m", "room_memory.ros_client",
    ], check=True)


if __name__ == "__main__":
    {"up": start, "stop": stop}[sys.argv[1]]()

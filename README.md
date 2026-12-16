# Selective Room Memory for Low-Cost Indoor Robot Navigation

YiLin Wang and FeiYu Chen · CSCI 5551 · University of Minnesota

## Overview

How much of a familiar apartment does a robot need to remember to find a refrigerator?

MemoryNavi organizes 194 objects across eight regions into room-level JSON records. Qwen combines the relevant records with live camera images to choose a target. ROS 2 and Nav2 use a floor map, depth measurements and lidar to drive the robot to a viewpoint. The robot stops, takes a photo and describes what it sees.

## Demo

Both Webots runs use the `selective` policy. Each starts with two of the apartment’s eight room records. The teal line traces the robot’s path, and the orange ring marks the target.

### 1. Find the refrigerator · Living room → kitchen

https://github.com/user-attachments/assets/3c7fa881-bcd7-4a31-bf33-6aca1b433810

The robot starts with 99 of 194 object records, reaches its planned viewpoint and photographs the red refrigerator.

[MP4, 0:27](media/refrigerator.mp4) · [View the photo](media/start.jpg)

### 2. Find the potted tree · Kitchen → west bedroom

https://github.com/user-attachments/assets/929657df-c2e9-43f3-8d7e-5682b825976f

Starting from the refrigerator, the robot uses an initial set of 75 object records. Nav2 times out 17 cm from the planned viewpoint. The agent identifies the potted tree in the photo taken after stopping.

[MP4, 0:34](media/navigation.mp4) · [View the photo](media/confirmation.jpg)

Recorded in Webots R2025a with `qwen4-35b-a3b`. Motion plays at 4× speed.

## Installation

Use a Linux desktop with Docker, Make, Python 3.12 with venv, and [Webots R2025a](https://flathub.org/apps/com.cyberbotics.webots) installed through Flatpak. The Docker image runs ROS 2 Humble and Nav2.

```bash
flatpak install flathub com.cyberbotics.webots
cp .env.example .env
make setup
```

Set `QWEN_BASE_URL`, `QWEN_API_KEY` and `QWEN_MODEL` in `.env` for an OpenAI-compatible endpoint with image input and native tool calling. The default model is Qwen3.6-35B-A3B.

## Usage

Start the apartment and run the kitchen refrigerator task.

```bash
make up
make demo
```

To choose a different target or memory policy, run a single task from the robot's current position.

```bash
.venv/bin/python src/main.py --policy complete \
  "Find the potted tree in the west bedroom, stop and take a photo."
```

| Policy | Room information available to the robot |
|---|---|
| `selective` (default) | Current room, best matching room and connecting doors, with more rooms on request |
| `complete` | All rooms and objects |
| `task_only` | Floor geometry and live observations |

The robot saves its selected photo in `output/`. Run `make stop` to close the simulation.

## Project Structure

- `src/agent/` — Qwen instructions and navigation tools
- `src/spatial_memory/` — Room retrieval, depth projection and viewpoint planning
- `src/ros2/` — Webots bridge and Nav2 launch files
- `assets/` — Adapted [Webots apartment](https://github.com/cyberbotics/webots/blob/R2025a/projects/samples/environments/indoor/worlds/complete_apartment.wbt), floor map and room records
- `config/` — Navigation and ROS settings

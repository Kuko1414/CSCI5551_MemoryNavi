"""Keep four full tool turns and the current camera views in the model input."""
import base64
import json


def block(name, data):
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"<{name}>\n{text}\n</{name}>"


def image_slot(frame, image, variant):
    metadata = {key: frame[key] for key in ("image_id", "observation_id", "pose", "width", "height")}
    metadata["variant"] = variant
    encoded = base64.b64encode(image.content).decode("ascii")
    return {"metadata": metadata, "image_url": {"url": "data:image/jpeg;base64," + encoded}}


class ContextWindow:
    def __init__(self):
        self.observations = []
        self.projection = []
        self.last_pose = None
        self.failed_waypoints = {}

    def observe(self, frames, images):
        self.observations = [
            image_slot(frame, image, frame["direction"]) for frame, image in zip(frames, images)
        ]
        self.projection = []

    def project(self, frame, images):
        self.projection = [
            image_slot(frame, image, variant)
            for image, variant in zip(images, ("bbox_on_original", "selected_region"))
        ]

    def assemble(self, messages, memory, remaining, fresh):
        # Agno also emits media as user messages. Reattach the latest images once,
        # with their original frame IDs, after the retained assistant/tool pairs.
        instructions, turns = [], []
        task = None
        for message in messages:
            role = message["role"]
            if role in ("system", "developer"):
                instructions.append(message["content"])
            elif role == "user" and task is None:
                task = message
            elif role == "assistant":
                turns.append([message])
            elif role == "tool":
                turns[-1].append(message)

        progress = dict(pose=self.last_pose, requests_remaining=remaining,
                        failed_waypoints=list(self.failed_waypoints.values()),
                        current_view_after_last_motion=fresh)
        instructions.extend([block("task_progress", progress), block("room_memory", memory)])
        result = [dict(role="system", content="\n\n".join(instructions)), task]
        for turn in turns[-4:]:
            result.extend(turn)

        slots = self.observations + self.projection
        refs = [slot["metadata"] for slot in slots]
        parts = [dict(type="text", text=block("current_images", refs))]
        parts.extend(dict(type="image_url", image_url=slot["image_url"]) for slot in slots)
        result.append(dict(role="user", content=parts))
        return result

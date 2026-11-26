"""Bound native request history without changing Agno's archived messages."""
from __future__ import annotations

import base64
import copy
import hashlib
import json

MAX_IMAGES = 4
MAX_ROUNDS = 4
MEDIA_NOTICE = 'The tool call above generated the attached media.'


def text_content(message):
    content = message.get('content', '')
    return content if isinstance(content, str) else '\n'.join(
        part['text'] for part in content or [] if part.get('type') == 'text')


class ContextWindow:
    def __init__(self, run_id):
        self.run_id = run_id
        self.task_input = None
        self.observations = []
        self.projection = []
        self.last_action = None
        self.blocked_waypoint = None
        self.last_pose = None
        self.tools_completed = 0

    def register(self, name, content, images):
        """Only a new successful observation replaces the current image group."""
        if not isinstance(content, dict):
            return
        self.tools_completed += 1
        pose = content.get('pose')
        if pose is not None:
            self.last_pose = pose
        if name in ('navigate_to', 'approach_target', 'recover_navigation'):
            self.last_action = dict(tool=name, **{k: content[k] for k in (
                'arrived', 'status', 'reason', 'start_pose', 'target', 'goal_pose', 'pose',
                'distance_to_target_m', 'distance_to_memory_boundary_m', 'position_error_m',
                'yaw_error_rad', 'displacement_m', 'within_requested_distance',
                'requested_distance_m', 'image_id') if k in content})
            if name == 'navigate_to' and content.get('navigation_mode') == 'global_route':
                if content.get('status') in ('goal_occupied', 'no_path'):
                    self.blocked_waypoint = dict(target=content['target'], status=content['status'],
                                                 reason=content.get('reason'))
                elif self.blocked_waypoint and self.blocked_waypoint['target'] == content.get('target'):
                    self.blocked_waypoint = None
        if not images or name not in ('get_observation', 'pose_projection'):
            return
        if name == 'get_observation':
            frames = content.get('frames', [content])
            if not 1 <= len(images) <= 2 or len(frames) != len(images):
                raise ValueError('observation_image_group_mismatch')
            self.observations = [self._slot(frame, image, frame.get('direction', 'front'))
                                 for frame, image in zip(frames, images)]
            self.projection = []
        else:
            source = next((s for s in self.observations
                           if s['metadata']['image_id'] == content.get('image_id')), None)
            if source is None:
                # Old same-episode frames may still be projected, but their
                # media never displaces the latest observation group.
                return
            if len(images) != 2:
                raise ValueError('projection_image_group_mismatch')
            self.projection = [self._slot(source['metadata'], image, variant,
                projection={k: content[k] for k in ('bbox', 'crop', 'distance_m') if k in content})
                for image, variant in zip(images, ('bbox_on_original', 'selected_region'))]

    def _slot(self, frame, image, variant, projection=None):
        metadata = {k: frame.get(k) for k in ('image_id', 'capture_session_id', 'episode',
            'observation_id', 'pose', 'frame_id', 'width', 'height')}
        metadata.update(run_id=self.run_id, timestamp=frame.get('timestamp', frame.get('stamp')),
                        variant=variant)
        if not metadata['image_id']:
            raise ValueError('image_reference_required')
        if projection is not None:
            metadata['projection'] = projection
            if variant == 'selected_region' and 'crop' in projection:
                x0, y0, x1, y1 = projection['crop']['roi_pixels']
                metadata.update(width=x1-x0, height=y1-y0)
        data = image.content
        return dict(metadata=metadata, sha256=hashlib.sha256(data).hexdigest(),
                    image_url={'url':'data:image/jpeg;base64,' + base64.b64encode(data).decode()})

    def assemble(self, body, *, requests_completed, motion_generation, budget_remaining):
        original = body['messages']
        systems, prefix, rounds = [], [], []
        task_message = None
        removed_images = 0
        for raw in original:
            message = copy.deepcopy(raw)
            parts = message.get('content')
            if isinstance(parts, list):
                removed_images += sum(p.get('type') == 'image_url' for p in parts)
                message['content'] = [p for p in parts if p.get('type') != 'image_url']
                if not message['content']:
                    continue
                if all(p.get('type') == 'text' for p in message['content']):
                    message['content'] = text_content(message)
            if message['role'] == 'user' and text_content(message) == MEDIA_NOTICE:
                continue
            if message['role'] in ('system', 'developer'):
                systems.append(message)
            elif message['role'] == 'user' and self.task_input is not None and text_content(message) == self.task_input:
                task_message = message
            elif message['role'] == 'assistant':
                rounds.append([message])
            elif rounds:
                rounds[-1].append(message)
            else:
                prefix.append(message)
        selected = rounds[-MAX_ROUNDS:]
        progress = dict(requests_completed=requests_completed, tools_completed=self.tools_completed,
            discarded_decision_rounds=max(0, len(rounds)-MAX_ROUNDS),
            last_pose=self.last_pose, last_navigation=self.last_action,
            motion_generation=motion_generation, budget_remaining=budget_remaining,
            current_observation_ids=[s['metadata']['image_id'] for s in self.observations])
        if self.blocked_waypoint is not None:
            progress['blocked_waypoint'] = self.blocked_waypoint
        messages = [*systems, dict(role='system', content='<task_progress>\n' +
                    json.dumps(progress, ensure_ascii=False, separators=(',', ':')) + '\n</task_progress>')]
        if task_message is not None:
            messages.append(task_message)
        messages.extend(prefix)
        messages.extend(m for decision in selected for m in decision)
        slots = [*self.observations, *self.projection]
        refs = [{**s['metadata'], 'image_order':i+1, 'sha256':s['sha256']} for i,s in enumerate(slots)]
        if slots:
            parts = [dict(type='text', text='<current_images>\n' +
                     json.dumps(refs, ensure_ascii=False, separators=(',', ':')) + '\n</current_images>')]
            parts.extend(dict(type='image_url', image_url=s['image_url']) for s in slots)
            messages.append(dict(role='user', content=parts))
        body['messages'] = messages
        audit = dict(max_images=MAX_IMAGES, max_decision_rounds=MAX_ROUNDS,
            input_messages=len(original), output_messages=len(messages),
            available_decision_rounds=len(rounds), retained_decision_rounds=len(selected),
            removed_serialized_images=removed_images, images=refs, progress=progress,
            retained_tool_call_ids=[c['id'] for decision in selected for m in decision
                                    for c in m.get('tool_calls', [])])
        return body, audit

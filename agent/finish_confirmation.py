"""Verify metric and visual evidence for object-approach completion."""
import json
import math
import re

from openai import APIError


_DISTANCE = r'(\d+(?:\.\d+)?)\s*(厘米|公分|米|cm|meters?|metres?|m)'
_OBJECT_RANGE = re.compile(
    rf'(?:目标(?:的)?(?:水平)?边界|距离目标)\s*{_DISTANCE}\s*(?:以内|内)'
    rf'|\bwithin\s+{_DISTANCE}\s+of\s+(?:(?:the|its)\s+)?'
    r'(?:target|object|horizontal boundary)\b',
    re.IGNORECASE,
)
_SIGNED_METRES = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)'
_WAYPOINT = re.compile(
    rf'^\s*(?:请\s*)?(?:前往|导航至|到达)\s*(?:坐标|航点)\s*'
    rf'[（(]\s*({_SIGNED_METRES})\s*[,，]\s*({_SIGNED_METRES})\s*[）)]'
    rf'|^\s*(?:please\s+)?(?:go|navigate|move)\s+to\s+(?:coordinates?\s+|waypoint\s+)?'
    rf'\(\s*({_SIGNED_METRES})\s*,\s*({_SIGNED_METRES})\s*\)',
    re.IGNORECASE,
)


def requested_waypoint(task):
    """Read the primary map coordinate from an explicit go-to instruction."""
    match = _WAYPOINT.match(task)
    if match is None:
        return None
    fields = match.groups()[:2] if match[1] is not None else match.groups()[2:]
    waypoint = [float(field) for field in fields]
    return waypoint if all(math.isfinite(value) for value in waypoint) else None


def requested_distance(task):
    """Read an explicit target distance in the public instruction."""
    match = _OBJECT_RANGE.search(task)
    if match is None:
        return None
    value, unit = match.groups()[:2] if match[1] is not None else match.groups()[2:]
    distance = float(value) / (100 if unit.lower() in ('cm', '厘米', '公分') else 1)
    return distance if math.isfinite(distance) and distance > 0 else None


async def verify_target(client, model, task, slots, *, cache_salt=None):
    """Check the cited view without showing the navigation agent's claim."""
    from .task_state import FINISH_REVIEW

    content = [dict(type='text', text=task)]
    content.extend(dict(type='image_url', image_url=slot['image_url']) for slot in slots)
    extra = {'chat_template_kwargs': {'enable_thinking': False}}
    if cache_salt:
        extra['cache_salt'] = cache_salt
    token = FINISH_REVIEW.set([dict(slot['metadata'], sha256=slot['sha256']) for slot in slots])
    try:
        response = await client.chat.completions.create(
            model=model, temperature=0, extra_body=extra,
            response_format={'type': 'json_object'},
            messages=[
                dict(role='system', content=(
                    'Verify the identity of the object requested by the user in the camera view. '
                    'Judge identity only. The robot has already checked the requested distance '
                    'using calibrated depth, so do not infer distance or include it in the verdict. '
                    'If two images are supplied, the first shows the frame with the measured box '
                    'and the second shows its crop. Use the full frame to establish the shape and '
                    'scene context of the object in that box. '
                    'Require visible distinguishing features consistent with the requested object '
                    'and its attributes. A blank surface, edge, color alone, or a plausible room '
                    'does not establish the identity. Take the scene and visible object shape into account. '
                    'Return JSON only with keys verdict and evidence. Verdict must be confirmed, '
                    'mismatch, or uncertain. Describe the visible feature or missing evidence.')),
                dict(role='user', content=content),
            ],
        )
        choice = response.choices[0].message.content if response.choices else None
        verdict = json.loads(choice or '{}')
        if (isinstance(verdict, dict) and verdict.get('verdict') in ('confirmed', 'mismatch', 'uncertain')
                and isinstance(verdict.get('evidence'), str) and verdict['evidence'].strip()):
            return {key: verdict[key] for key in ('verdict', 'evidence')}
    except (APIError, ValueError):
        pass
    finally:
        FINISH_REVIEW.reset(token)
    return dict(verdict='unavailable', evidence='Visual verification did not return a usable result.')

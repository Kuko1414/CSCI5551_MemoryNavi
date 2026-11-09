"""APF escape geometry and stop state, independent of ROS and evaluator data."""
from dataclasses import dataclass
import math

import numpy as np


@dataclass
class ApfConfig:
    robot_radius: float = .24
    trigger_clearance: float = .30
    release_clearance: float = .40
    influence_clearance: float = .50
    max_escape_linear: float = .08
    max_escape_angular: float = .4
    horizon: float = 1.
    prediction_dt: float = .05
    scan_timeout: float = .5
    command_timeout: float = .5
    release_scans: int = 3


def relative_target(pose, distance_m, yaw_deg):
    angle = pose[2] + math.radians(yaw_deg)
    return [pose[0]+distance_m*math.cos(angle), pose[1]+distance_m*math.sin(angle),
            math.atan2(math.sin(angle), math.cos(angle))]


def clearance(points, radius):
    return float(np.min(np.linalg.norm(points, axis=1))-radius) if len(points) else math.inf


def trajectory(v, w, config):
    t = np.arange(config.prediction_dt, config.horizon+config.prediction_dt/2, config.prediction_dt)
    if abs(w) < 1e-9:
        return np.column_stack((v*t, np.zeros_like(t)))
    return np.column_stack((v/w*np.sin(w*t), v/w*(1-np.cos(w*t))))


def potential(distances, influence):
    return np.sum(np.maximum(1/np.maximum(distances, .001)-1/influence, 0)**2, axis=-1)


def escape_velocity(points, config):
    """Choose an executable twist lowering potential without reducing clearance."""
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    if not len(points):
        return 0., 0., 'clear'
    ranges = np.linalg.norm(points, axis=1)
    distances = ranges-config.robot_radius
    minimum = float(np.min(distances))
    if minimum <= 0:
        return 0., 0., 'footprint_occupied'
    weights = np.maximum(1/distances-1/config.influence_clearance, 0)/distances**2
    force = np.sum(-points/ranges[:, None]*weights[:, None], axis=0)
    if np.linalg.norm(force) <= max(1e-8, np.sum(weights)*1e-6):
        return 0., 0., 'balanced_repulsion'
    initial = float(potential(distances, config.influence_clearance))
    best = None
    for v in np.linspace(-config.max_escape_linear, config.max_escape_linear, 5):
        if abs(v) < 1e-9:
            continue
        for w in np.linspace(-config.max_escape_angular, config.max_escape_angular, 5):
            path = trajectory(v, w, config)
            gaps = np.linalg.norm(points[None, :, :]-path[:, None, :], axis=2)-config.robot_radius
            if np.min(gaps) < max(0., minimum-1e-6):
                continue
            decrease = initial-float(potential(gaps[-1], config.influence_clearance))
            if decrease <= max(1e-8, initial*1e-8):
                continue
            score = (decrease, float(np.dot(path[-1], force)), -abs(w))
            if best is None or score > best[0]:
                best = (score, float(v), float(w))
    if best:
        return best[1], best[2], 'potential_decreased'
    # A circular footprint can rotate in place to align a lateral escape direction.
    direction = math.atan2(force[1], force[0])
    backward = math.atan2(math.sin(direction+math.pi), math.cos(direction+math.pi))
    turn = min((direction, backward), key=abs)
    if abs(turn) > math.radians(5):
        return 0., math.copysign(min(config.max_escape_angular, abs(turn)), turn), 'align_repulsion'
    return 0., 0., 'no_admissible_escape'


class MotionGate:
    """Ordinary stop never disables autonomous escape; explicit estop always does."""
    def __init__(self, config):
        self.config = config
        self.estop = False
        self.hold_nominal = True
        self.recovering = False
        self.release_count = 0
        self.stop_epoch = 0
        self.nominal = (0., 0.)
        self.nominal_at = -math.inf
        self.mode = 'stale_scan'
        self.reason = 'waiting_for_scan'
        self.minimum = math.inf

    def stop(self, emergency=False):
        self.estop = self.estop or emergency
        self.hold_nominal = True
        self.nominal = (0., 0.)
        self.nominal_at = -math.inf
        self.stop_epoch += 1

    def enable(self):
        self.estop = False
        self.hold_nominal = True  # Clearing estop does not replay an old command.
        self.nominal = (0., 0.)
        self.nominal_at = -math.inf

    def observe(self, minimum):
        self.minimum = minimum
        triggered = minimum < self.config.trigger_clearance and not self.recovering and not self.estop
        if triggered:
            self.recovering = True
            self.release_count = 0
            self.stop()
        if self.recovering:
            self.release_count = self.release_count+1 if minimum >= self.config.release_clearance else 0
            if self.release_count >= self.config.release_scans:
                self.recovering = False
                self.hold_nominal = True
                self.nominal_at = -math.inf
        return triggered

    def allowed(self, fresh):
        return fresh and not self.estop and not self.recovering

    def prepare(self, fresh):
        if not self.allowed(fresh):
            return False
        self.hold_nominal = False
        self.nominal = (0., 0.)
        self.nominal_at = -math.inf
        return True

    def command(self, v, w, now):
        if not self.estop and not self.recovering and not self.hold_nominal:
            self.nominal, self.nominal_at = (v, w), now

    def step(self, points, fresh, now):
        self.minimum = clearance(points, self.config.robot_radius)
        if self.estop:
            self.mode, self.reason = 'estop', 'explicit_emergency_stop'
        elif not fresh:
            self.mode, self.reason = 'stale_scan', 'scan_timeout'
        elif self.recovering:
            v, w, reason = escape_velocity(points, self.config)
            self.mode = 'repelling' if v or w else 'blocked'
            self.reason = reason
            return v, w
        elif self.hold_nominal:
            self.mode, self.reason = 'idle', 'waiting_for_new_motion'
        elif now-self.nominal_at >= self.config.command_timeout:
            self.mode, self.reason = 'idle', 'nominal_timeout'
        else:
            self.mode, self.reason = 'normal', 'nominal_motion'
            return self.nominal
        return 0., 0.

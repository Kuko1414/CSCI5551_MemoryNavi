"""Exercise escape geometry, stop precedence and clearance hysteresis."""
import math

import numpy as np
import pytest
from room_memory.apf import ApfConfig, MotionGate, clearance, escape_velocity, relative_target, trajectory


def test_relative_goal_rotates_before_translating():
    assert relative_target([1., 2., 0.], 1., 90.) == pytest.approx([1., 3., math.pi/2])
    assert relative_target([1., 2., math.pi/2], 1., 90.) == pytest.approx([0., 2., math.pi])
    assert relative_target([1., 2., 0.], 0., 60.) == pytest.approx([1., 2., math.pi/3])


def test_front_wall_produces_reverse_escape():
    cfg = ApfConfig()
    points = np.column_stack((np.full(21, .5), np.linspace(-1, 1, 21)))
    v, w, reason = escape_velocity(points, cfg)
    assert v < 0 and abs(v) <= .08 and abs(w) <= .4
    assert reason == 'potential_decreased'


def test_rear_obstacle_constrains_escape_and_balanced_gap_stops():
    cfg = ApfConfig()
    points = np.array([[.5, 0.], [-.58, 0.]])
    v, w, _ = escape_velocity(points, cfg)
    assert v < 0
    gaps = np.linalg.norm(points[None]-trajectory(v, w, cfg)[:, None], axis=2)-cfg.robot_radius
    assert gaps.min() >= clearance(points, cfg.robot_radius)-1e-6
    assert escape_velocity(np.array([[.5, 0.], [-.5, 0.]]), cfg) == (0., 0., 'balanced_repulsion')


@pytest.mark.parametrize('points', [
    [[.5, 0.], [0., .5], [-.8, 0.], [0., -.9]],
    [[0., .5], [-1., .5], [1., .5]],
    [[0., .4], [0., -.4], [.5, 0.], [-.5, 0.]],
])
def test_candidate_sweeps_preserve_all_around_clearance(points):
    cfg = ApfConfig()
    points = np.asarray(points)
    v, w, _ = escape_velocity(points, cfg)
    gaps = np.linalg.norm(points[None]-trajectory(v, w, cfg)[:, None], axis=2)-cfg.robot_radius
    assert gaps.min() >= clearance(points, cfg.robot_radius)-1e-6


def test_estop_overrides_apf_and_requires_explicit_enable_then_new_request():
    cfg = ApfConfig()
    gate = MotionGate(cfg)
    gate.observe(.26)
    gate.stop(emergency=True)
    gate.command(.25, 0., 1.)
    assert gate.step(np.array([[.5, 0.]]), True, 1.) == (0., 0.)
    assert not gate.prepare(True)
    gate.enable()
    for _ in range(3):
        gate.observe(.5)
    gate.command(.25, 0., 2.)
    assert gate.step(np.array([[.74, 0.]]), True, 2.) == (0., 0.)
    assert gate.prepare(True)
    gate.command(.25, 0., 3.)
    assert gate.step(np.array([[.74, 0.]]), True, 3.) == (.25, 0.)


def test_normal_stop_keeps_apf_active_and_late_nominal_cannot_override_it():
    cfg = ApfConfig()
    gate = MotionGate(cfg)
    gate.prepare(True)
    gate.command(.25, 0., 0.)
    assert gate.observe(.26)
    gate.stop(False)
    gate.command(.3, 0., 1.)
    assert gate.step(np.array([[.5, 0.]]), True, 1.)[0] < 0


def test_release_requires_three_consecutive_scans_and_does_not_resume():
    gate = MotionGate(ApfConfig())
    gate.observe(.29)
    for distance in [.4, .4, .39, .4, .4]:
        gate.observe(distance)
        assert gate.recovering
    gate.observe(.4)
    assert not gate.recovering and gate.hold_nominal
    gate.command(.25, 0., 0.)
    assert gate.step(np.array([[1., 0.]]), True, 0.) == (0., 0.)


def test_stale_scan_and_expired_nominal_stop_output():
    gate = MotionGate(ApfConfig())
    gate.prepare(True)
    gate.command(.25, 0., 0.)
    assert gate.step(np.empty((0, 2)), False, .1) == (0., 0.)
    assert gate.mode == 'stale_scan'
    assert gate.step(np.empty((0, 2)), True, .6) == (0., 0.)

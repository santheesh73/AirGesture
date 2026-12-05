from __future__ import annotations

import dataclasses

from naniksa.actions import Actuator, DryRunActuator
from naniksa.config import Config
from naniksa.controller import Controller, map_to_screen
from naniksa.gestures import Gesture
from tests.conftest import FakeClock

G = Gesture
SCREEN = (1920, 1080)
CENTRE = (0.5, 0.375)  # centre of the active box


def make(clock: FakeClock, **overrides):
    cfg = dataclasses.replace(Config(), **overrides)
    act = DryRunActuator(SCREEN)
    return Controller(cfg, act, clock=clock), act


def feed(ctrl, clock, gesture, anchor=CENTRE, frames=1, dy=0.0, dx=0.0):
    """Feed ``frames`` frames, moving the anchor by (dx, dy) per frame."""
    x, y = anchor if anchor is not None else (0, 0)
    for _ in range(frames):
        clock.tick()
        if anchor is not None:
            x, y = x + dx, y + dy
        ctrl.update(gesture, (x, y) if anchor is not None else None)
    return (x, y)


def test_dry_run_satisfies_actuator_protocol():
    assert isinstance(DryRunActuator(), Actuator)


def test_map_to_screen_box_and_clamp():
    cfg = Config()
    assert map_to_screen((cfg.box_x_min, cfg.box_y_min), cfg, SCREEN) == (1, 1)
    x, y = map_to_screen((0.0, 0.0), cfg, SCREEN)  # outside the box: clamped
    assert (x, y) == (1, 1)
    x, y = map_to_screen((1.0, 1.0), cfg, SCREEN)
    assert (x, y) == (SCREEN[0] - 2, SCREEN[1] - 2)  # never the exact corner
    x, y = map_to_screen((0.5, 0.375), cfg, SCREEN)
    assert abs(x - 959.5) < 1e-6 and abs(y - 539.5) < 1e-6


def test_cursor_follows_hand(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, anchor=(0.3, 0.3), frames=30)
    x0, _ = act.position
    feed(ctrl, clock, G.MOVE, anchor=(0.7, 0.3), frames=30)
    x1, _ = act.position
    assert x1 - x0 > 900  # 0.4 of a 0.7-wide box ~ 1097 px
    assert act.non_moves() == []


def test_move_only_when_position_changes(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, frames=60)
    # A perfectly still hand produces one move, not sixty.
    assert len(act.named("move_to")) == 1


def test_other_gestures_do_not_move(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.FIST, frames=10, dx=0.01)
    assert act.calls == []

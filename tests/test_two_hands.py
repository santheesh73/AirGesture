"""Opt-in two-hand zoom: pair selection, spread, controller and config."""
from __future__ import annotations

from spark.actions import DryRunActuator
from spark.app import build_parser, config_from_args
from spark.config import Config
from spark.controller import Controller, State
from spark.gestures import Gesture, pinch_spread
from spark.hand_tracker import Hand, select_hand, select_pair
from tests.conftest import FakeClock, make_hand

PINCH = dict(middle=False, ring=False, pinky=False, pinch="index", pinch_gap=0.1)


def _hand(side, dx=0.0, scale=1.0, **kw):
    return Hand(tuple(make_hand(shift=(dx, 0.0), scale=scale, **kw)), side, 0.9)


# ------------------------------------------------------------ pair selection
def test_a_left_right_pair_of_similar_size_is_a_pair():
    left, right = _hand("Left", -0.2), _hand("Right", 0.2)
    assert select_pair([right, left], 1.5) == (left, right)


def test_two_right_hands_or_very_different_sizes_are_not_a_pair():
    assert select_pair([_hand("Right", -0.2), _hand("Right", 0.2)], 1.5) is None
    # A much smaller hand: likely someone further away, not your other hand.
    assert select_pair([_hand("Left", -0.2), _hand("Right", 0.2, scale=0.4)], 1.5) is None
    assert select_pair([_hand("Left")], 1.5) is None
    assert select_pair([_hand("Left", -0.3), _hand("Right"), _hand("Left", 0.3)], 1.5) is None


def test_without_two_hand_mode_two_hands_are_still_ignored():
    # S3 is unchanged by default: the main loop only looks for a pair when
    # Config.two_hands is on, and select_hand rejects two hands.
    assert Config().two_hands is False
    hand, reason = select_hand([_hand("Left", -0.2), _hand("Right", 0.2)])
    assert hand is None and reason == "multiple"


def test_spread_grows_as_the_hands_move_apart():
    near = pinch_spread(make_hand(shift=(-0.1, 0), **PINCH), make_hand(shift=(0.1, 0), **PINCH))
    far = pinch_spread(make_hand(shift=(-0.3, 0), **PINCH), make_hand(shift=(0.3, 0), **PINCH))
    assert near is not None and far is not None and far > near


# ---------------------------------------------------------------- controller
def _ctrl(**cfg):
    act = DryRunActuator()
    clock = FakeClock()
    return Controller(Config(start_paused=False, **cfg), act, clock=clock), act


def test_spreading_zooms_in_and_closing_zooms_out():
    ctrl, act = _ctrl(zoom_step=0.3)
    for spread in (2.0, 2.35, 2.7):  # apart: two steps in
        ctrl.two_hands(spread)
    for spread in (2.25, 1.9):  # together: two steps out
        ctrl.two_hands(spread)
    assert act.named("zoom") == [("zoom", 1), ("zoom", 1), ("zoom", -1), ("zoom", -1)]
    assert not act.named("move_to", "click", "mouse_down")


def test_a_tracking_jump_is_capped():
    ctrl, act = _ctrl(zoom_step=0.1, max_zoom_steps_per_frame=3)
    ctrl.two_hands(1.0)
    ctrl.two_hands(5.0)  # a glitch: 40 steps
    assert act.named("zoom") == [("zoom", 3)]


def test_locked_two_hands_do_nothing():
    act = DryRunActuator()
    ctrl = Controller(Config(), act, clock=FakeClock())  # starts locked (S1)
    for spread in (1.0, 2.0, 3.0):
        ctrl.two_hands(spread)
    assert act.calls == []


def test_two_hands_release_a_drag_and_never_click():
    ctrl, act = _ctrl()
    ctrl.state = State.DRAGGING
    ctrl.two_hands(None)
    assert act.named("mouse_up") == [("mouse_up",)]
    ctrl.state = State.PINCHING
    ctrl.two_hands(None)
    assert ctrl.state is State.ACTIVE and not act.named("click")


def test_releasing_the_pinches_stops_zooming():
    ctrl, act = _ctrl(zoom_step=0.3)
    ctrl.two_hands(2.0)
    ctrl.two_hands(None)
    assert not ctrl.zooming
    ctrl.two_hands(3.0)  # a new zoom starts from here: no jump
    assert act.named("zoom") == []
    assert ctrl.last_gesture is Gesture.ZOOM


# ------------------------------------------------------------------- config
def test_two_hands_flag_and_validation():
    assert config_from_args(build_parser().parse_args(["--two-hands"])).two_hands is True
    errors = Config(two_hands=True, allowed_hand="left").validate()
    assert any("two_hands" in e for e in errors)
    assert Config(two_hands=True).validate() == []


def test_real_zoom_always_releases_ctrl(monkeypatch):
    import sys

    import pytest

    from spark.actions import PyAutoGUIActuator

    class FakePG:
        class FailSafeException(Exception):
            pass

        def __init__(self):
            self.calls = []

        def keyDown(self, k):
            self.calls.append(("down", k))

        def keyUp(self, k):
            self.calls.append(("up", k))

        def scroll(self, n):
            raise RuntimeError("scroll failed")

    monkeypatch.setattr(sys, "platform", "win32")
    act = PyAutoGUIActuator.__new__(PyAutoGUIActuator)
    act._pg = FakePG()
    with pytest.raises(RuntimeError):
        act.zoom(1)
    assert act._pg.calls == [("down", "ctrl"), ("up", "ctrl")]

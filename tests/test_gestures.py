from __future__ import annotations

import pytest

from naniksa.config import Config
from naniksa.gestures import Debouncer, Gesture, GestureRecognizer, classify, measure
from tests.conftest import make_hand

CFG = Config()

POSES = {
    Gesture.MOVE: dict(index=True, middle=False, ring=False, pinky=False),
    Gesture.SCROLL: dict(index=True, middle=True, ring=False, pinky=False),
    Gesture.VOLUME: dict(index=True, middle=True, ring=True, pinky=False),
    Gesture.OPEN_PALM: dict(index=True, middle=True, ring=True, pinky=True, thumb=True),
    Gesture.FIST: dict(index=False, middle=False, ring=False, pinky=False),
    Gesture.LEFT_PINCH: dict(index=True, middle=False, ring=False, pinky=False, pinch="index"),
    Gesture.RIGHT_PINCH: dict(index=True, middle=True, ring=False, pinky=False, pinch="middle"),
}


@pytest.mark.parametrize("expected", list(POSES), ids=lambda g: g.name)
def test_every_pose(expected):
    assert classify(make_hand(**POSES[expected]), CFG) is expected


@pytest.mark.parametrize("expected", list(POSES), ids=lambda g: g.name)
def test_half_scale_same_gesture(expected):
    lm = make_hand(**POSES[expected], scale=0.5, shift=(0.1, -0.05))
    assert classify(lm, CFG) is expected


def test_left_pinch_with_middle_up_prefers_index():
    lm = make_hand(index=True, middle=True, ring=False, pinky=False, pinch="index")
    assert classify(lm, CFG) is Gesture.LEFT_PINCH


def test_thumb_on_curled_finger_is_fist_not_pinch():
    lm = make_hand(index=False, middle=False, ring=False, pinky=False, thumb=False)
    m = measure(lm)
    # The thumb really is touching the curled index tip...
    assert m.index_gap < CFG.pinch_on
    # ...but the curled finger has no reach, so this is a fist, not a click.
    assert m.index_reach < CFG.pinch_reach
    assert classify(lm, CFG) is Gesture.FIST


def test_pinch_hysteresis():
    between = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index", pinch_gap=0.33)
    beyond = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index", pinch_gap=0.42)
    # 0.33 is above pinch_on: a fresh pinch does not start...
    assert classify(between, CFG, previous=Gesture.MOVE) is Gesture.MOVE
    # ...but an existing pinch holds until the gap passes pinch_off.
    assert classify(between, CFG, previous=Gesture.LEFT_PINCH) is Gesture.LEFT_PINCH
    assert classify(beyond, CFG, previous=Gesture.LEFT_PINCH) is Gesture.MOVE


def test_bad_landmarks_give_none():
    assert classify([(0.5, 0.5)] * 5, CFG) is Gesture.NONE
    assert classify([(0.5, 0.5)] * 21, CFG) is Gesture.NONE  # zero hand size


def test_aspect_ratio_is_respected():
    # In a 4:3 frame, normalised x distances are physically 1.33x longer.
    lm = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index", pinch_gap=0.25)
    assert classify(lm, CFG, aspect=1.0) is Gesture.LEFT_PINCH
    assert classify(lm, CFG, aspect=4 / 3) is Gesture.MOVE


def test_debouncer_needs_stable_frames():
    d = Debouncer(3)
    assert d.update(Gesture.MOVE) is Gesture.NONE
    assert d.update(Gesture.MOVE) is Gesture.NONE
    assert d.update(Gesture.MOVE) is Gesture.MOVE


def test_debouncer_flicker_resets_count():
    d = Debouncer(3)
    for _ in range(3):
        d.update(Gesture.MOVE)
    # Flicker: two FIST frames, one MOVE, two FIST — never three in a row.
    for g in (Gesture.FIST, Gesture.FIST, Gesture.MOVE, Gesture.FIST, Gesture.FIST):
        assert d.update(g) is Gesture.MOVE
    assert d.update(Gesture.FIST) is Gesture.FIST


def test_recognizer_combines_hysteresis_and_debounce():
    r = GestureRecognizer(CFG)
    pinch = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index")
    loose = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index", pinch_gap=0.33)
    out = [r.update(pinch) for _ in range(3)]
    assert out == [Gesture.NONE, Gesture.NONE, Gesture.LEFT_PINCH]
    # Loosening into the hysteresis band does not release the pinch.
    assert all(r.update(loose) is Gesture.LEFT_PINCH for _ in range(5))
    r.reset()
    assert r.update(pinch) is Gesture.NONE

"""Pure gesture logic: 21 hand landmarks in, one Gesture out. No I/O."""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from spark.config import Config

Point = tuple[float, float]

# MediaPipe hand landmark indices.
WRIST = 0
THUMB_TIP = 4
INDEX_MCP = 5  # index knuckle: the pointer anchor, it barely moves during a pinch
INDEX_PIP, INDEX_TIP = 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_PIP, PINKY_TIP = 18, 20
NUM_LANDMARKS = 21

ANCHOR = INDEX_MCP

#: Landmarks the cursor can follow (Config.pointer). The knuckle barely moves
#: during a pinch; the fingertip feels more natural but moves as you pinch.
POINTERS = {"tip": INDEX_TIP, "knuckle": INDEX_MCP}


class Gesture(Enum):
    NONE = "NONE"
    MOVE = "MOVE"
    LEFT_PINCH = "LEFT_PINCH"
    RIGHT_PINCH = "RIGHT_PINCH"
    SCROLL = "SCROLL"
    VOLUME = "VOLUME"
    OPEN_PALM = "OPEN_PALM"
    FIST = "FIST"
    # Extra poses with no default action, for custom bindings.
    PINKY = "PINKY"  # only the pinky up
    ROCK = "ROCK"  # index + pinky up
    # Two-hand gesture (opt-in, Config.two_hands): never remappable.
    ZOOM = "ZOOM"  # both hands pinching; spread apart / together to zoom


@dataclass(frozen=True)
class Measurements:
    """Hand-size–normalised measurements used by the classifier."""

    hand_size: float
    index: bool
    middle: bool
    ring: bool
    pinky: bool
    index_gap: float  # thumb tip ↔ index tip, in hand sizes
    middle_gap: float  # thumb tip ↔ middle tip, in hand sizes
    index_reach: float  # wrist ↔ index tip, in hand sizes
    middle_reach: float  # wrist ↔ middle tip, in hand sizes


def _dist(a: Point, b: Point, aspect: float) -> float:
    # Normalised x and y have different pixel scales (e.g. 640 vs 480), so
    # stretch x by the frame aspect ratio to measure true geometric distance.
    return math.hypot((a[0] - b[0]) * aspect, a[1] - b[1])


def measure(landmarks: Sequence[Point], aspect: float = 1.0) -> Measurements | None:
    """Compute measurements, or None if the landmarks are unusable."""
    if len(landmarks) != NUM_LANDMARKS:
        return None
    lm = landmarks
    size = _dist(lm[WRIST], lm[MIDDLE_MCP], aspect)
    if size <= 1e-6:
        return None

    def extended(tip: int, pip: int) -> bool:
        # Tip further from the wrist than its PIP joint: robust to hand tilt.
        return _dist(lm[tip], lm[WRIST], aspect) > _dist(lm[pip], lm[WRIST], aspect)

    return Measurements(
        hand_size=size,
        index=extended(INDEX_TIP, INDEX_PIP),
        middle=extended(MIDDLE_TIP, MIDDLE_PIP),
        ring=extended(RING_TIP, RING_PIP),
        pinky=extended(PINKY_TIP, PINKY_PIP),
        index_gap=_dist(lm[THUMB_TIP], lm[INDEX_TIP], aspect) / size,
        middle_gap=_dist(lm[THUMB_TIP], lm[MIDDLE_TIP], aspect) / size,
        index_reach=_dist(lm[WRIST], lm[INDEX_TIP], aspect) / size,
        middle_reach=_dist(lm[WRIST], lm[MIDDLE_TIP], aspect) / size,
    )


def classify(
    landmarks: Sequence[Point],
    config: Config,
    previous: Gesture = Gesture.NONE,
    aspect: float = 1.0,
) -> Gesture:
    """Classify one frame. ``previous`` is the last raw gesture, for pinch hysteresis."""
    m = measure(landmarks, aspect)
    if m is None:
        return Gesture.NONE

    # Pinches first: a pinching hand often also matches a pose rule.
    left_thr = config.pinch_off if previous is Gesture.LEFT_PINCH else config.pinch_on
    right_thr = config.pinch_off if previous is Gesture.RIGHT_PINCH else config.pinch_on
    if m.index_gap < left_thr and m.index_reach > config.pinch_reach and m.index_gap <= m.middle_gap:
        return Gesture.LEFT_PINCH
    if m.middle_gap < right_thr and m.middle_reach > config.pinch_reach and m.middle_gap < m.index_gap:
        return Gesture.RIGHT_PINCH

    fingers = (m.index, m.middle, m.ring, m.pinky)
    if all(fingers):
        return Gesture.OPEN_PALM
    if not any(fingers):
        return Gesture.FIST
    if fingers == (True, False, False, False):
        return Gesture.MOVE
    if fingers == (True, True, False, False):
        return Gesture.SCROLL
    if fingers == (True, True, True, False):
        return Gesture.VOLUME
    if fingers == (False, False, False, True):
        return Gesture.PINKY
    if fingers == (True, False, False, True):
        return Gesture.ROCK
    return Gesture.NONE


class Debouncer:
    """A new gesture becomes active only after ``stable_frames`` identical frames."""

    def __init__(self, stable_frames: int) -> None:
        self._stable = stable_frames
        self.reset()

    def reset(self) -> None:
        self.active = Gesture.NONE
        self._candidate = Gesture.NONE
        self._count = 0

    def update(self, gesture: Gesture) -> Gesture:
        if gesture is self._candidate:
            self._count += 1
        else:
            self._candidate = gesture
            self._count = 1
        if self._count >= self._stable:
            self.active = gesture
        return self.active


class GestureRecognizer:
    """Classifier with pinch hysteresis plus debouncing, for one tracked hand."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._debouncer = Debouncer(config.stable_frames)
        self.raw = Gesture.NONE

    def reset(self) -> None:
        self._debouncer.reset()
        self.raw = Gesture.NONE

    def update(self, landmarks: Sequence[Point], aspect: float = 1.0) -> Gesture:
        self.raw = classify(landmarks, self._config, self.raw, aspect)
        return self._debouncer.update(self.raw)


def pinch_spread(left: Sequence[Point], right: Sequence[Point], aspect: float = 1.0) -> float | None:
    """Distance between the two hands' pinch points, in (mean) hand sizes.

    A pinch point is the midpoint of the thumb tip and index tip. Dividing by
    hand size makes zooming feel the same near or far from the camera.
    """
    ml, mr = measure(left, aspect), measure(right, aspect)
    if ml is None or mr is None:
        return None

    def point(lm: Sequence[Point]) -> Point:
        return ((lm[THUMB_TIP][0] + lm[INDEX_TIP][0]) / 2, (lm[THUMB_TIP][1] + lm[INDEX_TIP][1]) / 2)

    return _dist(point(left), point(right), aspect) / ((ml.hand_size + mr.hand_size) / 2)

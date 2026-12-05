"""Shared test helpers. Tests never touch a camera, the network or the real mouse."""
from __future__ import annotations

import pytest


class FakeClock:
    """A controllable replacement for time.monotonic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def tick(self, dt: float = 1 / 30) -> float:
        self.now += dt
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


# --------------------------------------------------------------- synthetic hand
# An upright right hand in normalised image coordinates: wrist at the bottom,
# fingers pointing up (smaller y). Hand size (wrist -> middle knuckle) = 0.2.
_WRIST = (0.50, 0.80)
_FINGERS = {
    # name: (x, mcp_y, (pip, dip, tip) rise above the mcp when extended)
    "index": (0.45, 0.61, (0.07, 0.11, 0.15)),
    "middle": (0.50, 0.60, (0.07, 0.11, 0.15)),
    "ring": (0.55, 0.61, (0.07, 0.11, 0.14)),
    "pinky": (0.59, 0.63, (0.055, 0.09, 0.12)),
}
# Curled finger: PIP lifts a little, DIP and tip fold back down towards the palm.
_CURLED = (-0.05, -0.02, 0.03)
_THUMB_BASE = [(0.43, 0.76), (0.38, 0.71), (0.35, 0.66)]
_THUMB_OUT = (0.33, 0.62)
_THUMB_TUCKED = (0.47, 0.645)  # resting across the curled index / middle


def make_hand(
    index: bool = True,
    middle: bool = True,
    ring: bool = True,
    pinky: bool = True,
    thumb: bool = False,
    pinch: str | None = None,
    pinch_gap: float = 0.1,
    shift: tuple[float, float] = (0.0, 0.0),
    scale: float = 1.0,
) -> list[tuple[float, float]]:
    """Build 21 synthetic landmarks.

    ``pinch="index"`` / ``"middle"`` puts the thumb tip ``pinch_gap`` hand sizes
    beside that fingertip. ``scale`` shrinks/grows the hand around the wrist
    (distance from camera); ``shift`` moves the whole hand.
    """
    pts: list[tuple[float, float]] = [_WRIST]
    pts += _THUMB_BASE
    pts.append(_THUMB_OUT if thumb else _THUMB_TUCKED)
    tips: dict[str, tuple[float, float]] = {}
    for name, up in (("index", index), ("middle", middle), ("ring", ring), ("pinky", pinky)):
        x, mcp_y, rises = _FINGERS[name]
        pts.append((x, mcp_y))
        offsets = rises if up else tuple(-c for c in _CURLED)
        for rise in offsets:
            pts.append((x, mcp_y - rise))
        tips[name] = pts[-1]

    size = 0.2
    if pinch == "index":
        tx, ty = tips["index"]
        pts[4] = (tx - pinch_gap * size, ty)
    elif pinch == "middle":
        tx, ty = tips["middle"]
        pts[4] = (tx + pinch_gap * size, ty)
    elif pinch is not None:
        raise ValueError(pinch)

    wx, wy = _WRIST
    dx, dy = shift
    return [(wx + (x - wx) * scale + dx, wy + (y - wy) * scale + dy) for x, y in pts]


@pytest.fixture
def hand():
    return make_hand

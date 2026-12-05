"""Pure controller: debounced gestures in, Actuator calls out. No I/O of its own."""
from __future__ import annotations

import time
from enum import Enum
from typing import Callable

from naniksa.actions import Actuator
from naniksa.config import Config
from naniksa.filters import OneEuroFilter
from naniksa.gestures import Gesture

Point = tuple[float, float]


class State(Enum):
    ACTIVE = "ACTIVE"


def map_to_screen(
    point: Point, config: Config, screen: tuple[int, int]
) -> tuple[float, float]:
    """Map a normalised camera point inside the active box to screen pixels.

    The result is clamped ``edge_margin_px`` inside every edge, so our own
    moves never land on a PyAutoGUI fail-safe corner.
    """
    w, h = screen
    nx = (point[0] - config.box_x_min) / (config.box_x_max - config.box_x_min)
    ny = (point[1] - config.box_y_min) / (config.box_y_max - config.box_y_min)
    m = config.edge_margin_px
    x = min(max(nx * (w - 1), m), w - 1 - m)
    y = min(max(ny * (h - 1), m), h - 1 - m)
    return x, y


class Controller:
    def __init__(
        self,
        config: Config,
        actuator: Actuator,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.actuator = actuator
        self.clock = clock
        self.state = State.ACTIVE
        self._screen = actuator.screen_size()
        self._fx = OneEuroFilter(config.min_cutoff, config.beta, config.d_cutoff)
        self._fy = OneEuroFilter(config.min_cutoff, config.beta, config.d_cutoff)
        self._last_pos: tuple[int, int] | None = None
        self._lost_since: float | None = None

    # ----------------------------------------------------------- per frame
    def update(self, gesture: Gesture | None, anchor: Point | None) -> None:
        """Advance one frame. ``gesture=None`` means no usable hand this frame."""
        now = self.clock()
        if gesture is None or anchor is None:
            self._no_hand(now)
            return
        self._lost_since = None
        if gesture is Gesture.MOVE:
            self._move(anchor, now)

    def _no_hand(self, now: float) -> None:
        if self._lost_since is None:
            self._lost_since = now
        if now - self._lost_since >= self.config.hand_lost_grace_s:
            self._reset_tracking()

    @property
    def hand_lost(self) -> bool:
        """True once the hand has been gone longer than the grace period."""
        return (
            self._lost_since is not None
            and self.clock() - self._lost_since >= self.config.hand_lost_grace_s
        )

    # ------------------------------------------------------------- helpers
    def _reset_tracking(self) -> None:
        self._fx.reset()
        self._fy.reset()

    def _move(self, anchor: Point, now: float) -> None:
        x, y = map_to_screen(anchor, self.config, self._screen)
        fx = self._fx(x, now)
        fy = self._fy(y, now)
        w, h = self._screen
        m = self.config.edge_margin_px
        pos = (
            int(round(min(max(fx, m), w - 1 - m))),
            int(round(min(max(fy, m), h - 1 - m))),
        )
        if pos != self._last_pos:
            self.actuator.move_to(*pos)
            self._last_pos = pos

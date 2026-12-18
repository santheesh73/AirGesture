"""Pure controller: debounced gestures in, Actuator calls out. No I/O of its own.

States::

    LOCKED --palm 1 s--> ACTIVE --left pinch--> PINCHING --hold--> DRAGGING
       ^                   |  ^                    |                  |
       +---palm 1 s / P ---+  +---- release = click +---- release = mouse_up

Losing the hand releases a held button and never clicks. No hand for
``auto_lock_seconds`` locks (S2). Clicks and hotkeys are rate limited and
scroll / volume are capped per frame (S4).

MOVE, LEFT_PINCH and OPEN_PALM have fixed roles. Every other pose runs the
action bound to it in ``config.bindings`` (see bindings.py).
"""
from __future__ import annotations

import dataclasses
import math

import time
from collections import deque
from enum import Enum
from typing import Callable, Mapping

from spark.actions import Actuator
from spark.bindings import Action, parse_action
from spark.config import Config
from spark.filters import OneEuroFilter
from spark.gestures import Gesture
from spark.security import RateLimiter

Point = tuple[float, float]


class State(Enum):
    LOCKED = "LOCKED"
    ACTIVE = "ACTIVE"
    PINCHING = "PINCHING"
    DRAGGING = "DRAGGING"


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


def fit_box_to_screen(config: Config, frame: tuple[int, int], screen: tuple[int, int]) -> Config:
    """Return ``config`` with the active box shaped like the screen.

    Keeps the box's centre and width, and sets the height so that, in camera
    pixels, the box has the screen's aspect ratio. If that is taller than the
    picture, the box is narrowed instead. It is shifted, never cut, to stay
    inside the picture.
    """
    fw, fh = frame
    sw, sh = screen
    if not config.box_match_screen or min(fw, fh, sw, sh) <= 0:
        return config
    cx = (config.box_x_min + config.box_x_max) / 2
    cy = (config.box_y_min + config.box_y_max) / 2
    bw = config.box_x_max - config.box_x_min
    bh = bw * (fw / fh) * (sh / sw)  # normalised height giving the screen's ratio
    if bh > 1.0:
        bw, bh = bw / bh, 1.0
    cx = min(max(cx, bw / 2), 1 - bw / 2)
    cy = min(max(cy, bh / 2), 1 - bh / 2)
    return dataclasses.replace(
        config,
        box_x_min=cx - bw / 2, box_x_max=cx + bw / 2,
        box_y_min=cy - bh / 2, box_y_max=cy + bh / 2,
    )


class Controller:
    def __init__(
        self,
        config: Config,
        actuator: Actuator,
        clock: Callable[[], float] = time.monotonic,
        event_sink: Callable[[str], None] | None = None,
    ) -> None:
        self.config = config
        self.actuator = actuator
        self.clock = clock
        #: Receives "lock", "unlock" and "auto_lock" (e.g. for the audit log).
        self._event_sink = event_sink
        self._clicks = RateLimiter(
            max(1, int(config.max_clicks_per_second * config.click_window_s)),
            config.click_window_s,
            clock,
        )
        self.clicks_refused = 0
        self._hotkeys = RateLimiter(
            max(1, int(config.max_hotkeys_per_second * config.click_window_s)),
            config.click_window_s,
            clock,
        )
        self.hotkeys_refused = 0
        self.actions: dict[Gesture, Action] = {
            Gesture[name]: parse_action(action) for name, action in config.bindings.items()
        }
        self.state = State.LOCKED if config.start_paused else State.ACTIVE
        # Locked mode must not touch the actuator at all, so the screen size is
        # fetched lazily on the first real move.
        self._screen: tuple[int, int] | None = None
        self._fx = OneEuroFilter(config.min_cutoff, config.beta, config.d_cutoff)
        self._fy = OneEuroFilter(config.min_cutoff, config.beta, config.d_cutoff)
        self._last_pos: tuple[int, int] | None = None
        # Recent cursor positions, and when the pointing pose ended: a click
        # after a pose change goes back to where the user was aiming.
        self._trail: deque[tuple[float, tuple[int, int]]] = deque(maxlen=90)
        self._left_move_at: float | None = None
        self._lost_since: float | None = None
        # Pointer hold (see Config.hold_after_s).
        self._still_from: Point | None = None
        self._still_since = 0.0
        self._held_at: Point | None = None
        self._held_pos: tuple[float, float] | None = None
        self._offset = (0.0, 0.0)  # glide from the held spot after letting go
        self._offset_t = 0.0
        self._zoom_ref: float | None = None
        self.zooming = False  # both hands are pinching (two-hand zoom)
        self._palm_since: float | None = None
        self._palm_fired = False
        self._pinch_start = 0.0
        self._prev_gesture: Gesture | None = None
        self._latched = False  # a one-shot action already fired for this hold
        self._last_fire: dict[Gesture, float] = {}
        self._scroll_ref: float | None = None
        self._volume_ref: float | None = None
        self.last_gesture = Gesture.NONE

    # ------------------------------------------------------------ queries
    @property
    def locked(self) -> bool:
        return self.state is State.LOCKED

    @property
    def hand_lost(self) -> bool:
        """True once the hand has been gone longer than the grace period."""
        return (
            self._lost_since is not None
            and self.clock() - self._lost_since >= self.config.hand_lost_grace_s
        )

    @property
    def palm_progress(self) -> float:
        """0..1 progress of the open-palm hold that toggles the lock."""
        if self._palm_since is None or self._palm_fired:
            return 0.0
        held = self.clock() - self._palm_since
        return min(1.0, held / self.config.palm_hold_s)

    # ----------------------------------------------------------- per frame
    def set_bindings(self, bindings: Mapping[str, str]) -> None:
        """Use new gesture bindings from now on (validated by the caller)."""
        self.config = dataclasses.replace(self.config, bindings=dict(bindings))
        self.actions = {Gesture[name]: parse_action(action) for name, action in bindings.items()}

    def two_hands(self, spread: float | None) -> None:
        """Advance one frame with a valid two-hand pair (opt-in, Config.two_hands).

        ``spread`` is the distance between the two pinches in hand sizes, or
        None when the hands are not both pinching. The cursor does not move.
        """
        self._lost_since = None  # hands are present: no hand-loss or auto-lock
        self.last_gesture = Gesture.ZOOM if spread is not None else Gesture.NONE
        if self.state is State.LOCKED:
            self._zoom_ref, self.zooming = None, False
            return  # S1: nothing reaches the actuator while locked
        if self.state is State.DRAGGING:
            self.actuator.mouse_up()  # S5: never leave the button held
        self.state = State.ACTIVE  # an unfinished pinch is dropped, never clicked
        self._reset_tracking()
        self._palm_since, self._palm_fired = None, False
        self.zooming = spread is not None
        if spread is None:
            self._zoom_ref = None
            return
        if self._zoom_ref is None:
            self._zoom_ref = spread
            return
        step = self.config.zoom_step
        steps = int((spread - self._zoom_ref) / step)  # apart = zoom in
        self._zoom_ref += steps * step
        cap = self.config.max_zoom_steps_per_frame
        if abs(steps) > cap:
            # S4: a tracking glitch must not zoom wildly; drop the excess.
            steps = cap if steps > 0 else -cap
            self._zoom_ref = spread
        if steps:
            self.actuator.zoom(steps)

    def update(self, gesture: Gesture | None, anchor: Point | None) -> None:
        """Advance one frame. ``gesture=None`` means no usable hand this frame."""
        now = self.clock()
        if gesture is None or anchor is None:
            self._no_hand(now)
            return
        self._lost_since = None
        self.last_gesture = gesture
        self._zoom_ref, self.zooming = None, False

        if self._palm_toggle(gesture, now):
            return
        if self.state is State.LOCKED:
            return

        if self.state is State.PINCHING:
            if gesture is Gesture.LEFT_PINCH:
                self._feed_filter(anchor, now)  # keep warm, but the cursor stays frozen
                if now - self._pinch_start >= self.config.drag_hold_s:
                    self.actuator.mouse_down()
                    self.state = State.DRAGGING
                return
            # Released before the hold time: a click, on release.
            self.state = State.ACTIVE
            self._click("left")
        elif self.state is State.DRAGGING:
            if gesture is Gesture.LEFT_PINCH:
                self._move(anchor, now)
                return
            self.state = State.ACTIVE
            self.actuator.mouse_up()

        self._active(gesture, anchor, now)

    # ---------------------------------------------------------- lock logic
    def _palm_toggle(self, gesture: Gesture, now: float) -> bool:
        """Handle the open-palm hold. Returns True if the lock state changed."""
        if gesture is not Gesture.OPEN_PALM:
            self._palm_since = None
            self._palm_fired = False
            return False
        if self._palm_since is None:
            self._palm_since = now
        if self._palm_fired or now - self._palm_since < self.config.palm_hold_s:
            return False
        self._palm_fired = True  # one toggle per hold; lower the hand to re-arm
        if self.state is State.LOCKED:
            self.unlock()
        else:
            self.lock()
        return True

    def lock(self, reason: str = "lock") -> None:
        """Lock: release anything held, then ignore all input until unlocked.

        ``reason`` is "lock" (palm / P key) or "auto_lock" (no hand, S2).
        """
        if self.state is State.LOCKED:
            return
        self._release()
        self.state = State.LOCKED
        self._emit("auto_lock" if reason == "auto_lock" else "lock")

    def unlock(self) -> None:
        if self.state is not State.LOCKED:
            return
        self.state = State.ACTIVE
        self._reset_tracking()
        self._emit("unlock")

    def _emit(self, event: str) -> None:
        if self._event_sink is not None:
            self._event_sink(event)

    def shutdown(self) -> None:
        """Release any held button. Safe to call more than once."""
        self._release()

    # -------------------------------------------------------- active state
    def _active(self, gesture: Gesture, anchor: Point, now: float) -> None:
        if gesture is not self._prev_gesture:
            # A new gesture starts fresh: no carried-over scroll/volume travel,
            # and its one-shot action may fire once.
            if self._prev_gesture is Gesture.MOVE:
                self._left_move_at = now
            elif gesture is Gesture.MOVE:
                self._left_move_at = None
            self._prev_gesture = gesture
            self._latched = False
            self._scroll_ref = None
            self._volume_ref = None

        if gesture is Gesture.MOVE:
            self._move(anchor, now)
        elif gesture is Gesture.LEFT_PINCH:
            # The cursor freezes here so the click lands where the user aimed.
            self._rewind()
            self.state = State.PINCHING
            self._pinch_start = now
        else:
            action = self.actions.get(gesture)
            if action is not None:
                self._run(gesture, action, anchor[1], now)

    def _run(self, gesture: Gesture, action: Action, y: float, now: float) -> None:
        if action.kind == "scroll":
            self._scroll(y)
        elif action.kind == "volume":
            self._volume(y)
        elif action.kind != "none":
            self._one_shot(gesture, action, now)

    def _one_shot(self, gesture: Gesture, action: Action, now: float) -> None:
        # Fire once per hold of the pose, with a cooldown between holds.
        last = self._last_fire.get(gesture, float("-inf"))
        if self._latched or now - last < self.config.action_cooldown_s:
            return
        self._latched = True
        self._last_fire[gesture] = now
        if action.kind in ("left_click", "right_click", "double_click"):
            self._rewind()
        if action.kind == "left_click":
            self._click("left")
        elif action.kind == "right_click":
            self._click("right")
        elif action.kind == "double_click":
            self._click("left", count=2)
        elif action.kind == "hotkey":
            if self._hotkeys.allow():
                self.actuator.hotkey(action.keys)
            else:
                self.hotkeys_refused += 1

    def _rewind(self) -> None:
        """Put the cursor back where it was just before the pointing pose ended.

        Folding the index finger into a fist or a pinch drags the fingertip
        for a few frames while it still counts as pointing, so without this
        the click lands below the target.
        """
        if self._left_move_at is None or not self._trail or self.config.click_rewind_s <= 0:
            return
        cutoff = self._left_move_at - self.config.click_rewind_s
        target = self._trail[0][1]
        for t, pos in self._trail:
            if t > cutoff:
                break
            target = pos
        self._left_move_at = None  # once per pose change
        if target != self._last_pos:
            self.actuator.move_to(*target)
            self._last_pos = target

    def _click(self, button: str, count: int = 1) -> None:
        # S4: at most max_clicks_per_second clicks, left and right combined.
        # A double click is two clicks and is only sent if both fit.
        if self._clicks.allow(count):
            for _ in range(count):
                self.actuator.click(button)
        else:
            self.clicks_refused += count

    def _steps(self, ref: float | None, y: float, step: float) -> tuple[int, float]:
        """Whole steps of vertical travel since ``ref``; hand up (smaller y) is positive."""
        if ref is None:
            return 0, y
        travel = ref - y
        steps = int(travel / step)  # truncates towards zero
        return steps, ref - steps * step

    def _scroll(self, y: float) -> None:
        notches, self._scroll_ref = self._steps(self._scroll_ref, y, self.config.scroll_step)
        cap = self.config.max_scroll_notches_per_frame
        if abs(notches) > cap:
            # S4: a tracking glitch must not fling the page; drop the excess.
            notches = cap if notches > 0 else -cap
            self._scroll_ref = y
        if notches:
            self.actuator.scroll(notches)

    def _volume(self, y: float) -> None:
        steps, self._volume_ref = self._steps(self._volume_ref, y, self.config.volume_step)
        cap = self.config.max_volume_steps_per_frame
        if abs(steps) > cap:
            steps = cap if steps > 0 else -cap
            self._volume_ref = y
        for _ in range(abs(steps)):
            self.actuator.volume(steps > 0)

    # ----------------------------------------------------------- hand loss
    def _no_hand(self, now: float) -> None:
        if self._lost_since is None:
            self._lost_since = now
        lost_for = now - self._lost_since
        auto = self.config.auto_lock_seconds
        if auto > 0 and lost_for >= auto and self.state is not State.LOCKED:
            self.lock("auto_lock")  # S2: walked away
        if lost_for < self.config.hand_lost_grace_s:
            return  # brief tracking dropout: keep the current state
        # Hand lost: release, never click.
        self._release()
        self._reset_tracking()
        self._palm_since = None
        self._palm_fired = False
        self.last_gesture = Gesture.NONE

    def _release(self) -> None:
        if self.state is State.DRAGGING:
            self.actuator.mouse_up()
        if self.state in (State.PINCHING, State.DRAGGING):
            self.state = State.ACTIVE

    # -------------------------------------------------------------- cursor
    @property
    def pointer_held(self) -> bool:
        """True while the cursor is held still (the finger rested for hold_after_s)."""
        return self._held_at is not None

    def _reset_hold(self) -> None:
        self._still_from = None
        self._held_at = None
        self._held_pos = None
        self._offset = (0.0, 0.0)

    def _hold(self, anchor: Point, now: float, filtered: tuple[float, float]) -> bool:
        """Update the pointer hold. Returns True while the cursor must stay put."""
        cfg = self.config
        if cfg.hold_after_s <= 0:
            return False
        if self._held_at is not None:
            if math.dist(anchor, self._held_at) <= cfg.hold_release:
                return True
            # Let go: start from the held spot and glide to the finger.
            hx, hy = self._held_pos or filtered
            self._offset = (hx - filtered[0], hy - filtered[1])
            self._offset_t = now
            self._held_at = self._held_pos = None
            self._still_from, self._still_since = anchor, now
            return False
        if self._still_from is None or math.dist(anchor, self._still_from) > cfg.hold_radius:
            self._still_from, self._still_since = anchor, now
        elif now - self._still_since >= cfg.hold_after_s:
            self._held_at = anchor
            self._held_pos = self._glide(filtered, now)
            return True
        return False

    def _glide(self, filtered: tuple[float, float], now: float) -> tuple[float, float]:
        """The filtered position plus the fading offset left by a released hold."""
        ox, oy = self._offset
        if ox or oy:
            tau = self.config.hold_resume_s
            k = math.exp(-(now - self._offset_t) / tau) if tau > 0 else 0.0
            if k < 0.01:
                self._offset, k = (0.0, 0.0), 0.0
            ox, oy = ox * k, oy * k
        return filtered[0] + ox, filtered[1] + oy

    def _reset_tracking(self) -> None:
        self._reset_hold()
        self._trail.clear()
        self._left_move_at = None
        self._fx.reset()
        self._fy.reset()
        self._scroll_ref = None
        self._volume_ref = None
        self._latched = False
        self._prev_gesture = None

    def _feed_filter(self, anchor: Point, now: float) -> tuple[float, float]:
        if self._screen is None:
            self._screen = self.actuator.screen_size()
        x, y = map_to_screen(anchor, self.config, self._screen)
        return self._fx(x, now), self._fy(y, now)

    def _move(self, anchor: Point, now: float) -> None:
        filtered = self._feed_filter(anchor, now)
        if self._hold(anchor, now, filtered):
            return  # held: the filter stays warm, the cursor stays put
        fx, fy = self._glide(filtered, now)
        w, h = self._screen or self.actuator.screen_size()
        m = self.config.edge_margin_px
        pos = (
            int(round(min(max(fx, m), w - 1 - m))),
            int(round(min(max(fy, m), h - 1 - m))),
        )
        if pos != self._last_pos:
            self.actuator.move_to(*pos)
            self._last_pos = pos
        self._trail.append((now, pos))

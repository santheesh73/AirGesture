"""Main loop, command-line interface and preview overlay."""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from naniksa import __version__
from naniksa.actions import (
    Actuator,
    ActuatorUnavailable,
    DryRunActuator,
    EmergencyStop,
    PyAutoGUIActuator,
)
from naniksa.config import Config
from naniksa.controller import Controller, State
from naniksa.gestures import ANCHOR, Gesture, GestureRecognizer
from naniksa.hand_tracker import (
    CameraError,
    Hand,
    HandTracker,
    ModelError,
    ensure_model,
    select_hand,
)
from naniksa.security import AuditLogActuator, disable_network

EXIT_OK = 0
EXIT_CAMERA = 1
EXIT_CONFIG = 2

WINDOW = "Naniksa"

# Preview colours (BGR) and layout. Purely cosmetic, so they live here, not in Config.
_GREEN = (80, 200, 80)
_RED = (60, 60, 230)
_ORANGE = (0, 165, 255)
_WHITE = (255, 255, 255)
_GREY = (160, 160, 160)
_BAR_H = 34


def _err(msg: str) -> None:
    print(f"[naniksa] {msg}", file=sys.stderr)


# --------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="naniksa",
        description="Control your computer with one hand and your webcam. Runs fully locally.",
    )
    p.add_argument("--version", action="version", version=f"naniksa {__version__}")
    p.add_argument("--camera", type=int, metavar="N", help="camera index (default 0)")
    p.add_argument("--dry-run", action="store_true", help="print actions instead of moving the mouse")
    p.add_argument("--no-preview", action="store_true", help="hide the preview window (for screen sharing)")
    p.add_argument("--min-cutoff", type=float, help="One Euro min cutoff: lower = smoother, laggier (default 1.2)")
    p.add_argument("--beta", type=float, help="One Euro beta: higher = less lag on fast moves (default 0.01)")

    sec = p.add_argument_group("security")
    sec.add_argument("--start-active", action="store_true",
                     help="start unlocked (default: start locked; open palm 1 s unlocks)")
    sec.add_argument("--hand", choices=("any", "left", "right"),
                     help="only this hand may control the computer (default any)")
    sec.add_argument("--auto-lock", type=float, metavar="SECONDS",
                     help="lock after this long without a hand; 0 disables (default 30)")
    sec.add_argument("--offline", action="store_true",
                     help="never use the network; fail if the model is not downloaded yet")
    sec.add_argument("--model-sha256", metavar="HEX",
                     help="expected SHA-256 of the model file; refuse to start on mismatch")
    sec.add_argument("--audit-log", type=Path, metavar="PATH",
                     help="append a minimal JSON-lines log of clicks, scrolls and locks (never moves or images)")
    return p


def config_from_args(args: argparse.Namespace, base: Config | None = None) -> Config:
    cfg = base or Config()
    changes: dict[str, object] = {}
    if args.camera is not None:
        changes["camera_index"] = args.camera
    if args.dry_run:
        changes["dry_run"] = True
    if args.no_preview:
        changes["show_preview"] = False
    if args.min_cutoff is not None:
        changes["min_cutoff"] = args.min_cutoff
    if args.beta is not None:
        changes["beta"] = args.beta
    if args.start_active:
        changes["start_paused"] = False
    if args.hand is not None:
        changes["allowed_hand"] = args.hand
    if args.auto_lock is not None:
        changes["auto_lock_seconds"] = args.auto_lock
    if args.offline:
        changes["offline"] = True
    if args.model_sha256 is not None:
        changes["model_sha256"] = args.model_sha256
    if args.audit_log is not None:
        changes["audit_log_path"] = args.audit_log
    return dataclasses.replace(cfg, **changes)


# ------------------------------------------------------------------- preview
@dataclass
class OverlayInfo:
    fps: float
    hands: Sequence[Hand]
    selected: Hand | None
    reason: str
    gesture: Gesture = Gesture.NONE
    state: State = State.LOCKED
    palm_progress: float = 0.0


def draw_overlay(frame, info: OverlayInfo, config: Config, connections) -> None:
    """Draw the preview overlay in place. Nothing here is ever written to disk."""
    import cv2

    h, w = frame.shape[:2]

    # Active box: the region of the camera mapped onto the whole screen.
    cv2.rectangle(
        frame,
        (int(config.box_x_min * w), int(config.box_y_min * h)),
        (int(config.box_x_max * w), int(config.box_y_max * h)),
        _GREY,
        1,
    )

    for hand in info.hands:
        colour = _GREEN if hand is info.selected else _GREY
        pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks]
        for a, b in connections:
            cv2.line(frame, pts[a], pts[b], colour, 2)
        for pt in pts:
            cv2.circle(frame, pt, 3, _WHITE, -1)
        if hand is info.selected:
            cv2.circle(frame, pts[ANCHOR], 9, _ORANGE, 2)  # the pointer anchor

    # Top status bar.
    cv2.rectangle(frame, (0, 0), (w, _BAR_H), (30, 30, 30), -1)
    state_colour = {State.LOCKED: _RED, State.DRAGGING: _ORANGE}.get(info.state, _GREEN)
    cv2.putText(frame, info.state.name, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.65, state_colour, 2)
    cv2.putText(frame, info.gesture.name, (150, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _WHITE, 1)
    if info.palm_progress > 0:
        # Progress of the open-palm hold that locks / unlocks.
        cv2.rectangle(frame, (0, _BAR_H), (int(w * info.palm_progress), _BAR_H + 5), state_colour, -1)
    cv2.putText(frame, f"{info.fps:4.1f} FPS", (w - 110, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _WHITE, 1)

    note = {
        "multiple": "More than one hand - ignored",
        "not_allowed": "Hand not allowed - ignored",
    }.get(info.reason)
    if note:
        cv2.putText(frame, note, (10, _BAR_H + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _ORANGE, 2)

    cv2.putText(
        frame, "Processed locally - nothing saved", (10, h - 10),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, _GREY, 1,
    )


# ----------------------------------------------------------------- main loop
class _FPS:
    def __init__(self, smoothing: float) -> None:
        self.value = 0.0
        self._k = smoothing
        self._last: float | None = None

    def tick(self, now: float) -> float:
        if self._last is not None and now > self._last:
            inst = 1.0 / (now - self._last)
            self.value = inst if self.value == 0 else self.value + self._k * (inst - self.value)
        self._last = now
        return self.value


def _warn_wayland(config: Config) -> None:
    if sys.platform.startswith("linux") and not config.dry_run:
        if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
            _err("warning: Wayland session detected. Mouse control only works under X11; "
                 "log in with an X11 / Xorg session if the cursor does not move.")


def run(
    config: Config,
    *,
    tracker_factory: Callable[[Config, Path], object] = HandTracker,
    actuator: Actuator | None = None,
    model_resolver: Callable[[Config], Path] = ensure_model,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Run Naniksa until the user quits. Returns the process exit code."""
    if config.offline:
        disable_network()  # S9: from here on no socket can connect

    try:
        model_path = model_resolver(config)
    except ModelError as exc:
        _err(f"model error: {exc}")
        return EXIT_CONFIG

    if actuator is None:
        _warn_wayland(config)
        try:
            actuator = DryRunActuator(echo=True) if config.dry_run else PyAutoGUIActuator()
        except ActuatorUnavailable as exc:
            _err(f"{exc}. Use a desktop session (X11 on Linux) or --dry-run.")
            return EXIT_CONFIG

    audit: AuditLogActuator | None = None
    if config.audit_log_path is not None:
        try:
            audit = AuditLogActuator(actuator, config.audit_log_path)
        except OSError as exc:
            _err(f"cannot open audit log {config.audit_log_path}: {exc}")
            return EXIT_CONFIG
        actuator = audit

    controller = Controller(config, actuator, clock=clock,
                            event_sink=audit.log_event if audit else None)

    try:
        tracker = tracker_factory(config, model_path)
    except CameraError as exc:
        _err(f"camera error: {exc}")
        if audit:
            audit.close()
        return EXIT_CAMERA

    if audit:
        audit.log_event("session_start", version=__version__, dry_run=config.dry_run,
                        hand=config.allowed_hand)
    if controller.locked:
        _err(f"started LOCKED: hold an open palm for {config.palm_hold_s:g} s to unlock.")
    if not config.show_preview:
        _err("running without preview: press Ctrl+C to stop.")

    code = EXIT_OK
    try:
        _loop(config, tracker, controller)
    except CameraError as exc:
        _err(f"camera error: {exc}")
        code = EXIT_CAMERA
    except EmergencyStop as exc:
        _err(f"emergency stop: {exc}")
    except KeyboardInterrupt:
        pass
    finally:
        # S5/S10: whatever happened above, release the button and the camera.
        try:
            controller.shutdown()
        finally:
            tracker.close()  # type: ignore[attr-defined]
            if config.show_preview:
                import cv2

                cv2.destroyAllWindows()
            if audit:
                audit.log_event("session_end")
                audit.close()
    return code


def _loop(config: Config, tracker, controller: Controller) -> None:
    cv2 = None
    if config.show_preview:
        import cv2
    recognizer = GestureRecognizer(config)
    fps = _FPS(config.fps_smoothing)

    while True:
        frame = tracker.read()
        hand, reason = select_hand(frame.hands, config.allowed_hand)
        if hand is not None:
            gesture = recognizer.update(hand.landmarks, frame.aspect)
            controller.update(gesture, hand.landmarks[ANCHOR])
        else:
            # No hand, a disallowed hand or two hands (S3): nothing may act.
            controller.update(None, None)
            if controller.hand_lost:
                recognizer.reset()
            gesture = Gesture.NONE
        rate = fps.tick(time.monotonic())

        if cv2 is None:
            continue
        info = OverlayInfo(rate, frame.hands, hand, reason, gesture,
                           controller.state, controller.palm_progress)
        draw_overlay(frame.image, info, config, tracker.connections)
        cv2.imshow(WINDOW, frame.image)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q"), 27):
            return
        if key in (ord("p"), ord("P")):
            controller.lock("key")
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return  # window closed


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = config_from_args(args)
    errors = config.validate()
    if errors:
        for e in errors:
            _err(f"config error: {e}")
        return EXIT_CONFIG
    return run(config)

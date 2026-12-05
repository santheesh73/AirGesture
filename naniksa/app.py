"""Main loop, command-line interface and preview overlay."""
from __future__ import annotations

import argparse
import dataclasses
import sys
import time
from dataclasses import dataclass
from typing import Sequence

from naniksa import __version__
from naniksa.actions import (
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
    p.add_argument("--min-cutoff", type=float, help="One Euro min cutoff: lower = smoother, laggier")
    p.add_argument("--beta", type=float, help="One Euro beta: higher = less lag on fast moves")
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
def run(config: Config) -> int:
    try:
        model_path = ensure_model(config)
    except ModelError as exc:
        _err(f"model error: {exc}")
        return EXIT_CONFIG
    except OSError as exc:
        _err(f"could not download the hand model: {exc}")
        return EXIT_CONFIG

    try:
        actuator = DryRunActuator(echo=True) if config.dry_run else PyAutoGUIActuator()
    except ActuatorUnavailable as exc:
        _err(f"{exc}. Use a desktop session (X11 on Linux) or --dry-run.")
        return EXIT_CONFIG
    controller = Controller(config, actuator)

    try:
        tracker = HandTracker(config, model_path)
    except CameraError as exc:
        _err(f"camera error: {exc}")
        return EXIT_CAMERA

    cv2 = None
    if config.show_preview:
        import cv2

    recognizer = GestureRecognizer(config)
    fps = 0.0
    last = time.monotonic()
    try:
        while True:
            frame = tracker.read()
            hand, reason = select_hand(frame.hands, "any")
            if hand is not None:
                gesture = recognizer.update(hand.landmarks, frame.aspect)
                controller.update(gesture, hand.landmarks[ANCHOR])
            else:
                controller.update(None, None)
                if controller.hand_lost:
                    recognizer.reset()
                gesture = Gesture.NONE

            now = time.monotonic()
            dt = now - last
            last = now
            if dt > 0:
                inst = 1.0 / dt
                fps = inst if fps == 0 else fps + config.fps_smoothing * (inst - fps)

            if cv2 is not None:
                draw_overlay(frame.image, OverlayInfo(
                        fps, frame.hands, hand, reason, gesture,
                        controller.state, controller.palm_progress,
                    ), config, tracker.connections)
                cv2.imshow(WINDOW, frame.image)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
                if key in (ord("p"), ord("P")):
                    controller.lock("key")
                if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
    except CameraError as exc:
        _err(f"camera error: {exc}")
        return EXIT_CAMERA
    except EmergencyStop as exc:
        _err(f"emergency stop: {exc}")
    except KeyboardInterrupt:
        pass
    finally:
        # S5: never leave a mouse button held, whatever happened above.
        controller.shutdown()
        tracker.close()
        if cv2 is not None:
            cv2.destroyAllWindows()
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = config_from_args(args)
    return run(config)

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

from spark import __version__
from spark.actions import (
    Actuator,
    ActuatorUnavailable,
    DryRunActuator,
    EmergencyStop,
    PyAutoGUIActuator,
)
from spark import bindings as binding_rules
from spark.bindings import BindingError
from spark.config import CORNERS, DEFAULT_GESTURES_FILE, Config
from spark.controller import Controller, State, fit_box_to_screen
from spark.gestures import POINTERS, Gesture, GestureRecognizer, pinch_spread
from spark.hand_tracker import (
    CameraError,
    Hand,
    HandTracker,
    ModelError,
    ensure_model,
    select_hand,
    select_pair,
)
from spark.security import AuditLogActuator, disable_network

EXIT_OK = 0
EXIT_CAMERA = 1
EXIT_CONFIG = 2

WINDOW = "Spark"

# Preview colours (BGR) and layout. Purely cosmetic, so they live here, not in Config.
_GREEN = (80, 200, 80)
_RED = (60, 60, 230)
_ORANGE = (0, 165, 255)
_WHITE = (255, 255, 255)
_GREY = (160, 160, 160)
_BAR_H = 34
_MINI_BAR_H = 44
_SETTINGS_W = 74
_SETTINGS_LABEL = "Settings"


def _err(msg: str) -> None:
    print(f"[spark] {msg}", file=sys.stderr)


# --------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="spark",
        description="Control your computer with one hand and your webcam. Runs fully locally.",
    )
    p.add_argument("--version", action="version", version=f"spark {__version__}")
    p.add_argument("--camera", type=int, metavar="N", help="camera index (default 0)")
    p.add_argument("--dry-run", action="store_true", help="print actions instead of moving the mouse")
    p.add_argument("--no-preview", action="store_true", help="hide the preview window (for screen sharing)")
    p.add_argument("--full-preview", action="store_true",
                   help="show a normal preview window instead of the small always-on-top one")
    p.add_argument("--no-crop", action="store_true",
                   help="keep the camera's black borders instead of cropping them away")
    p.add_argument("--pointer", choices=("tip", "knuckle"),
                   help="what the cursor follows: index fingertip (default) or knuckle (steadier clicks)")
    p.add_argument("--box-shift", type=float, metavar="F",
                   help="move the grey box down (positive) or up (negative) by this "
                        "fraction of the picture height, e.g. 0.05")
    p.add_argument("--corner", choices=CORNERS,
                   help="screen corner of the mini preview (default bottom-right; press C to cycle)")
    p.add_argument("--min-cutoff", type=float, help="One Euro min cutoff: lower = smoother, laggier (default 1.2)")
    p.add_argument("--beta", type=float, help="One Euro beta: higher = less lag on fast moves (default 0.01)")

    cus = p.add_argument_group("custom gestures")
    cus.add_argument("--gestures", type=Path, metavar="FILE",
                     help='JSON file of bindings, e.g. {"ROCK": "hotkey:ctrl+c", "PINKY": "double_click"}')
    cus.add_argument("--bind", action="append", default=[], metavar="GESTURE=ACTION",
                     help="bind one gesture (repeatable; overrides --gestures), e.g. --bind ROCK=hotkey:alt+tab")
    cus.add_argument("--settings", action="store_true",
                     help="open the settings window to customise gestures (saved to gestures.json)")
    cus.add_argument("--list-gestures", action="store_true",
                     help="show the gesture bindings and allowed actions, then exit")

    sec = p.add_argument_group("security")
    sec.add_argument("--start-active", action="store_true",
                     help="start unlocked (default: start locked; open palm 1 s unlocks)")
    sec.add_argument("--two-hands", action="store_true",
                     help="allow two-hand zoom: pinch with both hands and spread them apart or together "
                          "(only a matching left + right pair; any other second hand is still ignored)")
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


def config_from_args(args: argparse.Namespace, base: Config | None = None,
                     saved_gestures: Path | None = DEFAULT_GESTURES_FILE) -> Config:
    cfg = base or Config()
    if args.gestures is None and saved_gestures is not None and saved_gestures.exists():
        args.gestures = saved_gestures  # what the settings window saved
    changes: dict[str, object] = {}
    if args.camera is not None:
        changes["camera_index"] = args.camera
    if args.dry_run:
        changes["dry_run"] = True
    if args.no_preview:
        changes["show_preview"] = False
    if args.full_preview:
        changes["preview_mode"] = "full"
    if args.pointer is not None:
        changes["pointer"] = args.pointer
    if args.box_shift is not None:
        changes["box_y_min"] = cfg.box_y_min + args.box_shift
        changes["box_y_max"] = cfg.box_y_max + args.box_shift
    if args.no_crop:
        changes["crop_black_borders"] = False
    if args.corner is not None:
        changes["mini_corner"] = args.corner
    if args.min_cutoff is not None:
        changes["min_cutoff"] = args.min_cutoff
    if args.beta is not None:
        changes["beta"] = args.beta
    if args.start_active:
        changes["start_paused"] = False
    if args.hand is not None:
        changes["allowed_hand"] = args.hand
    if args.two_hands:
        changes["two_hands"] = True
    if args.auto_lock is not None:
        changes["auto_lock_seconds"] = args.auto_lock
    if args.offline:
        changes["offline"] = True
    if args.model_sha256 is not None:
        changes["model_sha256"] = args.model_sha256
    if args.audit_log is not None:
        changes["audit_log_path"] = args.audit_log
    if args.gestures is not None or args.bind:
        # Defaults <- file <- --bind. Raises BindingError listing every problem.
        merged = dict(cfg.bindings)
        if args.gestures is not None:
            merged = binding_rules.merge(binding_rules.load_file(args.gestures), merged)
            changes["gestures_path"] = Path(args.gestures)
            if binding_rules.load_options(args.gestures).get("TWO_HAND_ZOOM") == "on":
                if changes.get("allowed_hand", cfg.allowed_hand) == "any":
                    changes["two_hands"] = True
                else:
                    _err("two-hand zoom is switched on in settings but needs --hand any; ignoring it.")
        if args.bind:
            merged = binding_rules.merge(binding_rules.parse_bind_args(args.bind), merged)
        changes["bindings"] = merged
    return dataclasses.replace(cfg, **changes)


def describe_bindings(config: Config) -> str:
    lines = ["Fixed gestures:"]
    lines += [f"  {name:<12} {role}" for name, role in binding_rules.FIXED.items()]
    lines.append("Remappable gestures:")
    for name in binding_rules.REMAPPABLE:
        action = config.bindings.get(name, "none")
        default = binding_rules.DEFAULT_BINDINGS[name]
        note = "" if action == default else f"   (default: {default})"
        lines.append(f"  {name:<12} {action}{note}")
    lines.append("Actions: " + ", ".join(binding_rules.CONTINUOUS + binding_rules.DISCRETE)
                 + ", hotkey:KEY+KEY (up to 4 keys)")
    lines.append("Hotkey keys: " + " ".join(sorted(binding_rules.ALLOWED_KEYS, key=lambda k: (len(k) > 1, k))))
    return "\n".join(lines)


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
    action: str = ""  # the custom/bound action of the current gesture, if any
    held: bool = False  # the pointer is being held still


def _state_colour(state: State) -> tuple[int, int, int]:
    return {State.LOCKED: _RED, State.DRAGGING: _ORANGE}.get(state, _GREEN)


def _gesture_label(info: OverlayInfo) -> str:
    label = f"{info.gesture.name} -> {info.action}" if info.action else info.gesture.name
    return f"{label} (HOLD)" if info.held else label


def _draw_full_bar(cv2, frame, info: OverlayInfo, w: int) -> None:
    """One-line status bar for the full-size preview."""
    colour = _state_colour(info.state)
    cv2.rectangle(frame, (0, 0), (w, _BAR_H), (30, 30, 30), -1)
    cv2.putText(frame, info.state.name, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.65, colour, 2)
    cv2.putText(frame, _gesture_label(info), (150, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _WHITE, 1)
    if info.palm_progress > 0:
        # Progress of the open-palm hold that locks / unlocks.
        cv2.rectangle(frame, (0, _BAR_H), (int(w * info.palm_progress), _BAR_H + 5), colour, -1)
    cv2.putText(frame, f"{info.fps:4.1f} FPS", (w - 110, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _WHITE, 1)


def settings_button_rect(width: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the Settings button in the mini preview's bar."""
    return width - 8 - _SETTINGS_W, 8, width - 8, _MINI_BAR_H - 10


def add_compact_bar(image, info: OverlayInfo):
    """Return the mini preview: a one-line status bar stacked ABOVE the camera
    image, so the bar never hides any of the picture."""
    import cv2

    w = image.shape[1]
    out = cv2.copyMakeBorder(image, _MINI_BAR_H, 0, 0, 0, cv2.BORDER_CONSTANT, value=(30, 30, 30))
    colour = _state_colour(info.state)
    font = cv2.FONT_HERSHEY_SIMPLEX
    baseline = _MINI_BAR_H - 14
    cv2.putText(out, info.state.name, (8, baseline), font, 0.75, colour, 2)
    left = 8 + cv2.getTextSize(info.state.name, font, 0.75, 2)[0][0] + 16
    bx0, by0, bx1, by1 = settings_button_rect(w)
    cv2.rectangle(out, (bx0, by0), (bx1, by1), (70, 70, 70), -1)
    cv2.rectangle(out, (bx0, by0), (bx1, by1), _GREY, 1)
    tw, th = cv2.getTextSize(_SETTINGS_LABEL, font, 0.45, 1)[0]
    cv2.putText(out, _SETTINGS_LABEL, (bx0 + (bx1 - bx0 - tw) // 2, by0 + (by1 - by0 + th) // 2),
                font, 0.45, _WHITE, 1)
    fps = f"{info.fps:.0f} FPS"
    fw = cv2.getTextSize(fps, font, 0.4, 1)[0][0]
    cv2.putText(out, fps, (bx0 - fw - 8, baseline), font, 0.4, _GREY, 1)
    label = _gesture_label(info)
    room = bx0 - fw - left - 20
    scale = 0.75
    # Shrink a long custom-action label so it still fits between state and FPS.
    while scale > 0.4 and cv2.getTextSize(label, font, scale, 2)[0][0] > room:
        scale -= 0.05
    cv2.putText(out, label, (left, baseline), font, scale, _WHITE, 2)
    if info.palm_progress > 0:
        # Progress of the open-palm hold, along the bottom of the bar.
        cv2.rectangle(out, (0, _MINI_BAR_H - 5), (int(w * info.palm_progress), _MINI_BAR_H - 1), colour, -1)
    return out


def draw_overlay(frame, info: OverlayInfo, config: Config, connections, compact: bool = False) -> None:
    """Draw the preview overlay in place. Nothing here is ever written to disk.

    ``compact`` is for the mini preview: no status bar is drawn on the image;
    add_compact_bar() puts it above the image.
    """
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
        colour = _GREEN if hand is info.selected or info.reason == "two_hands" else _GREY
        pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks]
        for a, b in connections:
            cv2.line(frame, pts[a], pts[b], colour, 2)
        for pt in pts:
            cv2.circle(frame, pt, 3, _WHITE, -1)
        if hand is info.selected:
            # What the cursor follows; filled while the pointer is held still.
            cv2.circle(frame, pts[POINTERS[config.pointer]], 9, _ORANGE, -1 if info.held else 2)

    if not compact:  # the mini preview's bar is added above the image instead
        _draw_full_bar(cv2, frame, info, w)
    note = {
        "multiple": "More than one hand - ignored",
        "two_hands": "Two hands: pinch both, then spread to zoom",
        "not_allowed": "Hand not allowed - ignored",
    }.get(info.reason)
    if note:
        top = 0 if compact else _BAR_H
        cv2.putText(frame, note, (10, top + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, _ORANGE, 2)

    if not compact:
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
    """Run Spark until the user quits. Returns the process exit code."""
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
        _loop(config, tracker, controller, actuator.screen_size())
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


def mini_window_rect(screen: tuple[int, int], frame: tuple[int, int],
                     config: Config, corner: str | None = None) -> tuple[int, int, int, int]:
    """(x, y, width, height) of the mini preview in a screen corner.

    Keeps the camera's aspect ratio and never places the window off-screen.
    The bottom gap is larger to leave room for the Windows taskbar.
    """
    corner = corner or config.mini_corner
    sw, sh = screen
    fw, fh = frame
    w = min(config.mini_width_px, sw)
    h = max(1, round(w * fh / fw)) + _MINI_BAR_H  # camera image + status bar above it
    x = config.mini_margin_px if corner.endswith("left") else sw - w - config.mini_margin_px
    y = config.mini_margin_px if corner.startswith("top") else sh - h - config.mini_bottom_px
    return max(0, x), max(0, y), w, h


def next_corner(corner: str) -> str:
    """The corner the C key moves the mini preview to next (clockwise)."""
    return CORNERS[(CORNERS.index(corner) + 1) % len(CORNERS)]


def _open_preview(cv2, config: Config, screen: tuple[int, int], frame_size: tuple[int, int],
                  corner: str) -> None:
    """Create the preview window; in mini mode make it small and always on top."""
    if config.preview_mode != "mini":
        cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
        return
    x, y, _, _ = mini_window_rect(screen, frame_size, config, corner)
    # AUTOSIZE: the window is exactly the size of the (already shrunk) image,
    # so Windows display scaling cannot squash or crop it.
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.moveWindow(WINDOW, x, y)
    topmost = getattr(cv2, "WND_PROP_TOPMOST", None)  # missing in some OpenCV builds
    if topmost is not None:
        try:
            cv2.setWindowProperty(WINDOW, topmost, 1)
        except cv2.error:
            _err("could not keep the preview on top of other windows.")


def open_settings(gestures_path: Path, running=None):
    """Open the settings window in its own process, so tracking keeps running.

    ``running`` is the process from a previous call: while that window is
    still open, a second one is not started. Returns the process.
    """
    import subprocess  # nosec B404 # justification: starts only this same Python with fixed arguments

    if running is not None and running.poll() is None:
        return running
    python = Path(sys.executable)
    # On Windows, pythonw.exe shows no console window for the settings window.
    windowless = python.with_name("pythonw.exe")
    if windowless.exists():
        python = windowless
    cmd = [str(python), "-m", "spark", "--settings", "--gestures", str(gestures_path)]
    root = Path(__file__).resolve().parent.parent
    return subprocess.Popen(cmd, cwd=root)  # nosec B603 # justification: fixed argv, no shell, our own module


class _BindingsWatcher:
    """Reload the bindings file when it changes, e.g. after Save in the settings window."""

    def __init__(self, path: Path | None, interval: float, two_hands: bool = False,
                 allowed_hand: str = "any") -> None:
        self.path, self.interval = path, interval
        #: Two-hand zoom switch; the settings checkbox can change it while running.
        self.two_hands = two_hands
        self._allowed_hand = allowed_hand
        self._next = 0.0
        self._stamp = self._mtime()

    def _mtime(self) -> float | None:
        try:
            return self.path.stat().st_mtime if self.path else None
        except OSError:
            return None

    def poll(self, now: float, controller: Controller) -> None:
        if self.path is None or now < self._next:
            return
        self._next = now + self.interval
        stamp = self._mtime()
        if stamp is None or stamp == self._stamp:
            return
        self._stamp = stamp
        try:
            bindings = binding_rules.merge(binding_rules.load_file(self.path))
            options = binding_rules.load_options(self.path)
        except BindingError as exc:
            _err(f"not reloading {self.path}: " + "; ".join(exc.errors))
            return
        errors = binding_rules.binding_errors(bindings)
        if errors:
            _err(f"not reloading {self.path}: " + "; ".join(errors))
            return
        controller.set_bindings(bindings)
        self.two_hands = options.get("TWO_HAND_ZOOM") == "on" and self._allowed_hand == "any"
        _err("gesture settings reloaded.")


def _two_hand_frame(pair, recognizers, controller: Controller, aspect: float) -> Gesture:
    """Feed one two-hand frame to the controller. Returns the gesture to show."""
    left = recognizers[0].update(pair[0].landmarks, aspect)
    right = recognizers[1].update(pair[1].landmarks, aspect)
    both_pinching = left is Gesture.LEFT_PINCH and right is Gesture.LEFT_PINCH
    spread = pinch_spread(pair[0].landmarks, pair[1].landmarks, aspect) if both_pinching else None
    controller.two_hands(spread)
    return Gesture.ZOOM if controller.zooming else Gesture.NONE


def _loop(config: Config, tracker, controller: Controller,
          screen: tuple[int, int] = (1920, 1080)) -> None:
    cv2 = None
    if config.show_preview:
        import cv2
    recognizer = GestureRecognizer(config)
    # Two-hand zoom: each hand of the pair gets its own debouncer.
    pair_recognizers = (GestureRecognizer(config), GestureRecognizer(config))
    fps = _FPS(config.fps_smoothing)
    window_open = False
    shown_size: tuple[int, int] | None = None
    box_for: tuple[int, int] | None = None
    corner = config.mini_corner
    gestures_path = config.gestures_path or DEFAULT_GESTURES_FILE
    watcher = _BindingsWatcher(gestures_path, config.gestures_reload_s,
                               config.two_hands, config.allowed_hand)
    settings_proc = None
    clicked = {"settings": False}

    def on_mouse(event, x, y, _flags, _param) -> None:
        if event == cv2.EVENT_LBUTTONUP and image_width[0]:
            x0, y0, x1, y1 = settings_button_rect(image_width[0])
            if x0 <= x <= x1 and y0 <= y <= y1:
                clicked["settings"] = True

    image_width = [0]

    while True:
        frame = tracker.read()
        if frame.image.shape[:2] != box_for:
            # First frame, or the black borders were just cropped: reshape the
            # active box for this picture so it matches the screen.
            box_for = frame.image.shape[:2]
            base = dataclasses.replace(config, bindings=controller.config.bindings)
            controller.config = fit_box_to_screen(base, (box_for[1], box_for[0]), screen)
        pair = select_pair(frame.hands, config.two_hand_max_size_ratio, frame.aspect) if watcher.two_hands else None
        if pair is not None:
            # Opt-in two-hand zoom: one person's left + right pair (S3 still
            # ignores any other second hand). The cursor stays put.
            hand, reason = None, "two_hands"
            recognizer.reset()
            gesture = _two_hand_frame(pair, pair_recognizers, controller, frame.aspect)
        else:
            for r in pair_recognizers:
                r.reset()
            hand, reason = select_hand(frame.hands, config.allowed_hand)
            if hand is not None:
                gesture = recognizer.update(hand.landmarks, frame.aspect)
                controller.update(gesture, hand.landmarks[POINTERS[config.pointer]])
            else:
                # No hand, a disallowed hand or two hands (S3): nothing may act.
                controller.update(None, None)
                if controller.hand_lost:
                    recognizer.reset()
                gesture = Gesture.NONE
        rate = fps.tick(time.monotonic())
        watcher.poll(time.monotonic(), controller)

        if cv2 is None:
            continue
        action = controller.actions.get(gesture)
        info = OverlayInfo(rate, frame.hands, hand, reason, gesture,
                           controller.state, controller.palm_progress,
                           str(action) if action is not None and action.kind != "none" else "",
                           controller.pointer_held)
        image = frame.image
        compact = config.preview_mode == "mini"
        if compact:
            h, w = image.shape[:2]
            _, _, mw, mh = mini_window_rect(screen, (w, h), config)
            image = cv2.resize(image, (mw, mh - _MINI_BAR_H), interpolation=cv2.INTER_AREA)
        draw_overlay(image, info, controller.config, tracker.connections, compact=compact)
        if compact:
            image = add_compact_bar(image, info)
        if not window_open:
            h, w = frame.image.shape[:2]
            _open_preview(cv2, config, screen, (w, h), corner)
            if compact:
                cv2.setMouseCallback(WINDOW, on_mouse)
            window_open = True
        elif compact and frame.image.shape[:2] != shown_size:
            # The picture changed shape (black borders were just cropped):
            # put the resized window back in its corner.
            h, w = frame.image.shape[:2]
            x, y, _, _ = mini_window_rect(screen, (w, h), config, corner)
            cv2.moveWindow(WINDOW, x, y)
        shown_size = frame.image.shape[:2]
        image_width[0] = image.shape[1]
        cv2.imshow(WINDOW, image)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q"), 27):
            return
        if compact and key in (ord("c"), ord("C")):
            corner = next_corner(corner)
            h, w = frame.image.shape[:2]
            x, y, _, _ = mini_window_rect(screen, (w, h), config, corner)
            cv2.moveWindow(WINDOW, x, y)
        if key in (ord("p"), ord("P")):
            controller.lock("key")
        if key in (ord("s"), ord("S")) or clicked["settings"]:
            clicked["settings"] = False
            settings_proc = open_settings(gestures_path, settings_proc)
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return  # window closed


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.settings:
        # Before loading the config: a broken gestures.json must not block fixing it.
        from spark.settings_window import open_window

        return open_window(args.gestures or DEFAULT_GESTURES_FILE)
    try:
        config = config_from_args(args)
    except BindingError as exc:
        for e in exc.errors:
            _err(f"gesture binding error: {e}")
        return EXIT_CONFIG
    errors = config.validate()
    if errors:
        for e in errors:
            _err(f"config error: {e}")
        return EXIT_CONFIG
    if args.list_gestures:
        print(describe_bindings(config))
        return EXIT_OK
    return run(config)

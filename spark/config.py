"""All tunable numbers for Spark live here, and nowhere else."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from spark.bindings import DEFAULT_BINDINGS, binding_errors

#: Default location for the downloaded model (next to the package, git-ignored).
#: Corners the mini preview can sit in, in the order the C key cycles them.
CORNERS = ("bottom-right", "bottom-left", "top-left", "top-right")

DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
#: Gesture bindings saved by the settings window; loaded at start-up if present.
DEFAULT_GESTURES_FILE = Path(__file__).resolve().parent.parent / "gestures.json"

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)


@dataclass(frozen=True)
class Config:
    # --- Camera ---------------------------------------------------------
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    #: Consecutive failed reads before we give up on the camera.
    max_failed_reads: int = 30
    #: Some webcams pad the picture with black bars. Crop them away so the
    #: active box (and so the whole screen) covers the real camera picture.
    crop_black_borders: bool = True
    #: Frames watched at start-up to find the bars (the brightest value seen
    #: per pixel is used, so a dark first frame does not fool it).
    border_probe_frames: int = 15
    #: A row/column whose average brightness (0-255) stays below this is a bar.
    border_threshold: float = 12.0
    #: Never crop to less than this fraction of the width or height.
    border_min_fraction: float = 0.4

    # --- Hand tracker ---------------------------------------------------
    #: Track two hands so we can *detect* a second hand and refuse input (S3).
    num_hands: int = 2
    min_detection_confidence: float = 0.6
    min_presence_confidence: float = 0.5
    min_tracking_confidence: float = 0.5

    # --- Model download ------------------------------------------------
    model_path: Path = DEFAULT_MODEL_DIR / "hand_landmarker.task"
    model_url: str = MODEL_URL
    download_timeout_s: float = 30.0
    max_model_bytes: int = 50 * 1024 * 1024

    # --- Gesture classification (all distances in hand sizes) ----------
    pinch_on: float = 0.28
    pinch_off: float = 0.38
    #: Fingertip must be this far from the wrist for a pinch to count; stops
    #: a thumb resting on a curled finger in a fist from clicking.
    pinch_reach: float = 1.1
    stable_frames: int = 3

    # --- Controller timing ---------------------------------------------
    drag_hold_s: float = 0.45
    #: Minimum time between two firings of the same one-shot action
    #: (right click, double click, hotkey, ...).
    action_cooldown_s: float = 0.6
    palm_hold_s: float = 1.0
    #: Brief tracking dropouts shorter than this are ignored, so a 1-frame
    #: miss does not end a drag. Longer gaps count as "hand lost".
    hand_lost_grace_s: float = 0.15

    # --- Scroll / volume (vertical movement in frame-height units) ------
    scroll_step: float = 0.03
    volume_step: float = 0.05

    # --- Cursor mapping -------------------------------------------------
    box_x_min: float = 0.15
    box_x_max: float = 0.85
    # Low in the picture: the pointer is the index knuckle, and the fingers
    # above it must stay in view when you reach for the top of the screen.
    box_y_min: float = 0.25
    box_y_max: float = 0.80
    #: Reshape the box to the screen's proportions (same centre and width), so
    #: moving your hand 1 cm sideways or up moves the cursor equally far.
    box_match_screen: bool = True
    #: What the cursor follows: "tip" (index fingertip) or "knuckle" (index
    #: knuckle, steadier when pinching to click).
    pointer: str = "tip"
    #: Pointer hold: when the pointer stays within ``hold_radius`` for this
    #: long, the cursor stays put (so trembling or pinching cannot nudge it)
    #: until the hand moves further than ``hold_release``. 0 disables.
    hold_after_s: float = 1.0
    #: How still counts as "not moving", as a fraction of the camera picture.
    hold_radius: float = 0.012
    #: How far to move to let go of a hold, as a fraction of the picture.
    hold_release: float = 0.03
    #: After letting go, the cursor glides from where it was held to your
    #: finger over about this long, instead of jumping.
    hold_resume_s: float = 0.25
    #: Changing pose (index -> fist, index -> pinch) drags the fingertip, and
    #: the cursor with it, before the new pose is recognised. A click then
    #: goes back to where the cursor was this long before you left the
    #: pointing pose. 0 turns it off.
    click_rewind_s: float = 0.25
    #: Keep our own moves this many pixels inside the screen edges so we never
    #: trip the PyAutoGUI corner fail-safe ourselves.
    edge_margin_px: int = 1

    # --- One Euro filter -----------------------------------------------
    min_cutoff: float = 1.2
    beta: float = 0.01
    d_cutoff: float = 1.0

    # --- Security -------------------------------------------------------
    #: S1: start locked; an open palm held for palm_hold_s unlocks.
    start_paused: bool = True
    #: S2: lock after this many seconds without a hand. 0 disables.
    auto_lock_seconds: float = 30.0
    #: S3: which hand may control the computer: "any", "left" or "right".
    allowed_hand: str = "any"
    #: Opt-in two-hand gestures (zoom). Relaxes S3 only for a matching
    #: left + right pair of similar size; any other second hand is still ignored.
    two_hands: bool = False
    #: A pair counts only if the bigger hand is at most this many times the smaller.
    two_hand_max_size_ratio: float = 1.5
    #: Change in distance between the two pinches, in hand sizes, per zoom step.
    zoom_step: float = 0.3
    #: S4: never more zoom steps than this in one frame.
    max_zoom_steps_per_frame: int = 3
    #: S4: click rate limit (left + right combined) over a sliding window.
    max_clicks_per_second: float = 4.0
    click_window_s: float = 1.0
    max_scroll_notches_per_frame: int = 10
    max_volume_steps_per_frame: int = 3
    #: Keyboard shortcuts fired by custom bindings, over the same window.
    max_hotkeys_per_second: float = 2.0
    #: S7: expected SHA-256 of the model (hex). None = pin on first download.
    model_sha256: str | None = None
    #: S9: never touch the network.
    offline: bool = False
    #: S12: optional JSON-lines audit log path.
    audit_log_path: Path | None = None

    # --- Custom gestures -------------------------------------------------
    #: Gesture name -> action for the remappable poses (see spark/bindings.py).
    bindings: Mapping[str, str] = field(default_factory=lambda: dict(DEFAULT_BINDINGS))
    #: The bindings file in use; Spark reloads it when it changes (e.g. after
    #: Save in the settings window). None = no file.
    gestures_path: Path | None = None
    #: How often to check that file for changes, in seconds.
    gestures_reload_s: float = 1.0

    # --- App ------------------------------------------------------------
    show_preview: bool = True
    #: "mini": a small always-on-top window in a screen corner, so you can work
    #: in other applications while seeing the camera. "full": a normal window.
    preview_mode: str = "mini"
    #: Width of the mini preview; the height follows the camera's aspect ratio.
    mini_width_px: int = 400
    #: Screen corner of the mini preview; press C in the preview to cycle.
    mini_corner: str = "bottom-right"
    #: Gap between the mini preview and the right screen edge.
    mini_margin_px: int = 24
    #: Gap above the bottom screen edge, leaving room for the Windows taskbar.
    mini_bottom_px: int = 72
    dry_run: bool = False
    #: Smoothing factor for the FPS read-out (exponential moving average).
    fps_smoothing: float = 0.1

    # ------------------------------------------------------------ validation
    def validate(self) -> list[str]:
        """Range-check every field. Returns all problems at once (empty = valid)."""
        errors: list[str] = []

        def check(ok: bool, msg: str) -> None:
            if not ok:
                errors.append(msg)

        def is_int(v: object) -> bool:
            return isinstance(v, int) and not isinstance(v, bool)

        def is_num(v: object) -> bool:
            return isinstance(v, (int, float)) and not isinstance(v, bool)

        def in_range(name: str, lo: float, hi: float, *, lo_open: bool = False, hi_open: bool = False) -> None:
            v = getattr(self, name)
            if not is_num(v) or v != v:  # also rejects NaN
                errors.append(f"{name} must be a number (got {v!r})")
                return
            lo_ok = v > lo if lo_open else v >= lo
            hi_ok = v < hi if hi_open else v <= hi
            if not (lo_ok and hi_ok):
                lb = "(" if lo_open else "["
                rb = ")" if hi_open else "]"
                errors.append(f"{name} must be in {lb}{lo}, {hi}{rb} (got {v!r})")

        def int_range(name: str, lo: int, hi: int) -> None:
            v = getattr(self, name)
            if not is_int(v) or not lo <= v <= hi:
                errors.append(f"{name} must be an integer in [{lo}, {hi}] (got {v!r})")

        int_range("camera_index", 0, 63)
        int_range("frame_width", 160, 3840)
        int_range("frame_height", 120, 2160)
        int_range("max_failed_reads", 1, 1000)
        check(isinstance(self.crop_black_borders, bool), "crop_black_borders must be true or false")
        int_range("border_probe_frames", 1, 300)
        in_range("border_threshold", 0.0, 255.0)
        in_range("border_min_fraction", 0.0, 1.0, lo_open=True)
        int_range("num_hands", 2, 4)
        for name in ("min_detection_confidence", "min_presence_confidence", "min_tracking_confidence"):
            in_range(name, 0.0, 1.0, lo_open=True)

        check(isinstance(self.model_url, str) and self.model_url.startswith("https://"),
              f"model_url must start with https:// (got {self.model_url!r})")
        in_range("download_timeout_s", 0.0, 300.0, lo_open=True)
        int_range("max_model_bytes", 1, 500 * 1024 * 1024)
        check(self.model_sha256 is None or (
            isinstance(self.model_sha256, str) and re.fullmatch(r"[0-9a-fA-F]{64}", self.model_sha256) is not None),
            "model_sha256 must be exactly 64 hex characters")

        in_range("pinch_on", 0.0, 1.5, lo_open=True, hi_open=True)
        in_range("pinch_off", 0.0, 1.5, lo_open=True, hi_open=True)
        if is_num(self.pinch_on) and is_num(self.pinch_off):
            check(self.pinch_on < self.pinch_off, "pinch_on must be smaller than pinch_off")
        in_range("pinch_reach", 0.0, 3.0, lo_open=True)
        int_range("stable_frames", 1, 30)

        in_range("drag_hold_s", 0.05, 5.0)
        in_range("action_cooldown_s", 0.0, 10.0)
        in_range("palm_hold_s", 0.2, 10.0)
        in_range("hand_lost_grace_s", 0.0, 2.0)
        in_range("scroll_step", 0.0, 1.0, lo_open=True)
        in_range("volume_step", 0.0, 1.0, lo_open=True)

        for name in ("box_x_min", "box_x_max", "box_y_min", "box_y_max"):
            in_range(name, 0.0, 1.0)
        if all(is_num(getattr(self, n)) for n in ("box_x_min", "box_x_max", "box_y_min", "box_y_max")):
            check(self.box_x_min < self.box_x_max, "box_x_min must be smaller than box_x_max")
            check(self.box_y_min < self.box_y_max, "box_y_min must be smaller than box_y_max")
        in_range("hold_after_s", 0.0, 10.0)
        in_range("hold_radius", 0.0, 0.2, lo_open=True)
        in_range("hold_release", 0.0, 0.5, lo_open=True)
        if is_num(self.hold_radius) and is_num(self.hold_release):
            check(self.hold_radius < self.hold_release, "hold_radius must be smaller than hold_release")
        in_range("hold_resume_s", 0.0, 5.0)
        in_range("click_rewind_s", 0.0, 1.0)
        check(self.pointer in ("tip", "knuckle"),
              f"pointer must be tip or knuckle (got {self.pointer!r})")
        check(isinstance(self.box_match_screen, bool), "box_match_screen must be true or false")
        int_range("edge_margin_px", 1, 100)

        in_range("min_cutoff", 0.0, 100.0, lo_open=True)
        in_range("beta", 0.0, 10.0)
        in_range("d_cutoff", 0.0, 100.0, lo_open=True)

        check(isinstance(self.start_paused, bool), "start_paused must be true or false")
        in_range("auto_lock_seconds", 0.0, 86400.0)
        check(isinstance(self.two_hands, bool), "two_hands must be true or false")
        if self.two_hands is True:
            check(self.allowed_hand == "any", "two_hands needs allowed_hand any (both hands take part)")
        in_range("two_hand_max_size_ratio", 1.0, 5.0)
        in_range("zoom_step", 0.0, 5.0, lo_open=True)
        int_range("max_zoom_steps_per_frame", 1, 20)
        check(self.allowed_hand in ("any", "left", "right"),
              f"allowed_hand must be any, left or right (got {self.allowed_hand!r})")
        in_range("max_clicks_per_second", 0.0, 20.0, lo_open=True)
        in_range("click_window_s", 0.0, 60.0, lo_open=True)
        if is_num(self.max_clicks_per_second) and is_num(self.click_window_s):
            check(self.max_clicks_per_second * self.click_window_s >= 1,
                  "max_clicks_per_second * click_window_s must allow at least one click")
        int_range("max_scroll_notches_per_frame", 1, 100)
        int_range("max_volume_steps_per_frame", 1, 20)
        in_range("max_hotkeys_per_second", 0.0, 10.0, lo_open=True)
        if is_num(self.max_hotkeys_per_second) and is_num(self.click_window_s):
            check(self.max_hotkeys_per_second * self.click_window_s >= 1,
                  "max_hotkeys_per_second * click_window_s must allow at least one hotkey")
        errors.extend(f"binding: {e}" for e in binding_errors(self.bindings))
        check(isinstance(self.offline, bool), "offline must be true or false")
        in_range("fps_smoothing", 0.0, 1.0, lo_open=True)
        in_range("gestures_reload_s", 0.1, 60.0)
        check(self.preview_mode in ("mini", "full"),
              f"preview_mode must be mini or full (got {self.preview_mode!r})")
        int_range("mini_width_px", 160, 1920)
        check(self.mini_corner in CORNERS,
              f"mini_corner must be one of {', '.join(CORNERS)} (got {self.mini_corner!r})")
        int_range("mini_margin_px", 0, 500)
        int_range("mini_bottom_px", 0, 500)
        return errors

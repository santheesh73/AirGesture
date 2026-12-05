"""All tunable numbers for Naniksa live here, and nowhere else."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: Default location for the downloaded model (next to the package, git-ignored).
DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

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
    right_click_cooldown_s: float = 0.6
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
    box_y_min: float = 0.10
    box_y_max: float = 0.65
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

    # --- App ------------------------------------------------------------
    show_preview: bool = True
    dry_run: bool = False
    #: Smoothing factor for the FPS read-out (exponential moving average).
    fps_smoothing: float = 0.1

"""Camera, model and MediaPipe HandLandmarker. The only module that touches them."""
from __future__ import annotations

import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from naniksa.config import Config

Point = tuple[float, float]


class CameraError(RuntimeError):
    """The webcam could not be opened or stopped delivering frames."""


class ModelError(RuntimeError):
    """The hand model is missing, could not be downloaded, or failed integrity checks."""


def _info(msg: str) -> None:
    print(f"[naniksa] {msg}", file=sys.stderr)


def ensure_model(config: Config) -> Path:
    """Return the model path, downloading it once if missing."""
    path = Path(config.model_path)
    if path.is_file():
        return path
    if not config.model_url.startswith("https://"):
        raise ModelError(f"refusing non-HTTPS model URL: {config.model_url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    _info(f"downloading hand model to {path} ...")
    with urllib.request.urlopen(config.model_url, timeout=config.download_timeout_s) as resp:  # nosec B310 # justification: scheme checked to be https above
        path.write_bytes(resp.read(config.max_model_bytes + 1))
    return path


@dataclass(frozen=True)
class Hand:
    """One detected hand in mirrored, normalised image coordinates (0..1)."""

    landmarks: tuple[Point, ...]
    handedness: str  # "Left" or "Right" (the user's real hand, as we mirror first)
    score: float


@dataclass
class TrackedFrame:
    image: object  # mirrored BGR numpy array for the preview; never stored
    hands: list[Hand]

    @property
    def aspect(self) -> float:
        h, w = self.image.shape[:2]  # type: ignore[attr-defined]
        return w / h if h else 1.0


def _hand_connections() -> list[tuple[int, int]]:
    from mediapipe.tasks.python import vision

    return [(c.start, c.end) for c in vision.HandLandmarksConnections.HAND_CONNECTIONS]


class HandTracker:
    """Owns the webcam and the HandLandmarker. Use as a context manager."""

    def __init__(self, config: Config, model_path: Path) -> None:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks.python import vision
        from mediapipe.tasks.python.core.base_options import BaseOptions

        self._cv2 = cv2
        self._mp = mp
        self._config = config
        self._last_ts = -1
        self._t0 = time.monotonic()
        self.connections = _hand_connections()

        self._cap = cv2.VideoCapture(config.camera_index)
        if not self._cap.isOpened():
            self._cap.release()
            raise CameraError(
                f"cannot open camera {config.camera_index}. Is it in use by another app, "
                "or is camera permission denied? Try --camera 1."
            )
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.frame_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.frame_height)
        # A one-frame buffer keeps latency low: we always process the newest frame.
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=config.num_hands,
            min_hand_detection_confidence=config.min_detection_confidence,
            min_hand_presence_confidence=config.min_presence_confidence,
            min_tracking_confidence=config.min_tracking_confidence,
        )
        try:
            self._landmarker = vision.HandLandmarker.create_from_options(options)
        except Exception:
            self._cap.release()
            raise

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _timestamp_ms(self) -> int:
        # detect_for_video requires strictly increasing timestamps.
        ts = int((time.monotonic() - self._t0) * 1000)
        if ts <= self._last_ts:
            ts = self._last_ts + 1
        self._last_ts = ts
        return ts

    def read(self) -> TrackedFrame:
        cv2 = self._cv2
        for _ in range(self._config.max_failed_reads):
            ok, frame = self._cap.read()
            if ok and frame is not None:
                break
        else:
            raise CameraError("camera stopped delivering frames")

        frame = cv2.flip(frame, 1)  # mirror so on-screen motion matches the hand
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, self._timestamp_ms())

        hands: list[Hand] = []
        for lms, cats in zip(result.hand_landmarks, result.handedness):
            label = cats[0].category_name if cats else "Unknown"
            score = float(cats[0].score) if cats else 0.0
            hands.append(Hand(tuple((float(p.x), float(p.y)) for p in lms), label, score))
        return TrackedFrame(frame, hands)

    def close(self) -> None:
        try:
            self._cap.release()
        finally:
            self._landmarker.close()


def select_hand(hands: Sequence[Hand], allowed: str = "any") -> tuple[Hand | None, str]:
    """Pick the single hand we may act on.

    Returns ``(hand, reason)`` where reason is ``"ok"``, ``"none"``,
    ``"multiple"`` (more than one allowed hand: ignore the frame) or
    ``"not_allowed"`` (hands present, but none of the allowed side).
    """
    if not hands:
        return None, "none"
    if allowed == "any":
        candidates = list(hands)
    else:
        candidates = [h for h in hands if h.handedness.lower() == allowed]
    if not candidates:
        return None, "not_allowed"
    if len(candidates) > 1:
        return None, "multiple"
    return candidates[0], "ok"

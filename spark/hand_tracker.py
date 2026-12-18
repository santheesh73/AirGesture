"""Camera, model and MediaPipe HandLandmarker. The only module that touches them."""
from __future__ import annotations

import hashlib
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from spark.config import Config

Point = tuple[float, float]

_CHUNK = 64 * 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")


class CameraError(RuntimeError):
    """The webcam could not be opened or stopped delivering frames."""


class ModelError(RuntimeError):
    """The hand model is missing, could not be downloaded, or failed integrity checks."""


def _info(msg: str) -> None:
    print(f"[spark] {msg}", file=sys.stderr)


# ------------------------------------------------------------ model download
def _is_https(url: str) -> bool:
    return urllib.parse.urlsplit(url).scheme.lower() == "https"


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse any redirect that would leave HTTPS (S8)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_https(newurl):
            raise ModelError(f"refusing redirect to non-HTTPS URL: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


Opener = Callable[[str, float], object]


def _default_opener(url: str, timeout: float):
    opener = urllib.request.build_opener(_HttpsOnlyRedirect())
    return opener.open(url, timeout=timeout)  # nosec B310 # justification: callers pass https URLs only and redirects are re-checked


def _download(config: Config, dest: Path, opener: Opener) -> None:
    """Hardened download: HTTPS only, timeout, size cap, .part file + atomic rename."""
    url = config.model_url
    if not _is_https(url):
        raise ModelError(f"refusing non-HTTPS model URL: {url}")
    cap = config.max_model_bytes
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    _info(f"downloading hand model (one time) to {dest} ...")
    try:
        part.unlink(missing_ok=True)
        with opener(url, config.download_timeout_s) as resp:  # type: ignore[attr-defined]
            final_url = resp.geturl()
            if not _is_https(final_url):
                raise ModelError(f"download ended on a non-HTTPS URL: {final_url}")
            length = resp.headers.get("Content-Length")
            if length is not None:
                try:
                    declared = int(length)
                except ValueError:
                    raise ModelError(f"invalid Content-Length: {length!r}") from None
                if declared > cap:
                    raise ModelError(f"model is {declared} bytes, over the {cap}-byte limit")
            total = 0
            with open(part, "xb") as fh:
                while True:
                    chunk = resp.read(_CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > cap:
                        raise ModelError(f"download exceeded the {cap}-byte limit")
                    fh.write(chunk)
                fh.flush()
                os.fsync(fh.fileno())
        if total == 0:
            raise ModelError("downloaded model is empty")
        os.replace(part, dest)  # atomic: never a half-written model at dest
    except ModelError:
        part.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, OSError) as exc:
        part.unlink(missing_ok=True)
        raise ModelError(f"download failed: {exc}") from exc
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def pin_path(model_path: Path) -> Path:
    return model_path.with_name(model_path.name + ".sha256")


def ensure_model(config: Config, opener: Opener | None = None) -> Path:
    """Return a verified model path, downloading it once if missing (S7, S8, S9)."""
    path = Path(config.model_path)
    pin = pin_path(path)
    if not path.is_file():
        if config.offline:
            raise ModelError(
                f"model not found at {path}, and --offline forbids downloading it. "
                "Run once without --offline to download it, or copy hand_landmarker.task there."
            )
        _download(config, path, opener or _default_opener)

    digest = sha256_file(path)
    fix = (
        f"If you did not change it, the file may have been tampered with. To re-download, "
        f"delete {path} and {pin} and run Spark again (online). "
        "If you trust this file, pass its hash with --model-sha256."
    )
    if config.model_sha256:
        if digest != config.model_sha256.lower():
            raise ModelError(
                f"model SHA-256 {digest} does not match --model-sha256 "
                f"{config.model_sha256.lower()}. Refusing to start. {fix}"
            )
        return path

    if pin.is_file():
        pinned = pin.read_text(encoding="ascii", errors="replace").strip().lower()
        if not _HEX64.fullmatch(pinned):
            raise ModelError(f"pinned hash file {pin} is corrupted. Refusing to start. {fix}")
        if digest != pinned:
            raise ModelError(
                f"model SHA-256 {digest} does not match the pinned {pinned}. Refusing to start. {fix}"
            )
    else:
        pin.write_text(digest + "\n", encoding="ascii")
        _info(f"pinned model SHA-256 {digest} in {pin}")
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


Box = tuple[int, int, int, int]  # x0, y0, x1, y1 (end exclusive)


def find_content_box(brightest, threshold: float, min_fraction: float) -> Box | None:
    """Where the real picture is inside black padding, or None if there is none.

    ``brightest`` is a greyscale image holding, per pixel, the brightest value
    seen over a few frames. Rows and columns whose average stays below
    ``threshold`` are padding. Returns None when nothing should be cropped,
    including when the result would be implausibly small (a very dark room).
    """
    h, w = brightest.shape[:2]
    cols = [i for i, v in enumerate(brightest.mean(axis=0)) if v >= threshold]
    rows = [i for i, v in enumerate(brightest.mean(axis=1)) if v >= threshold]
    if not cols or not rows:
        return None
    box = (cols[0], rows[0], cols[-1] + 1, rows[-1] + 1)
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw < w * min_fraction or bh < h * min_fraction:
        return None
    if (bw, bh) == (w, h):
        return None
    return box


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
        # Black-border detection: brightest value per pixel over the first frames.
        self._probe_left = config.border_probe_frames if config.crop_black_borders else 0
        self._brightest = None
        self._crop: Box | None = None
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
        frame = self._remove_black_borders(frame)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, self._timestamp_ms())

        hands: list[Hand] = []
        for lms, cats in zip(result.hand_landmarks, result.handedness):
            label = cats[0].category_name if cats else "Unknown"
            score = float(cats[0].score) if cats else 0.0
            hands.append(Hand(tuple((float(p.x), float(p.y)) for p in lms), label, score))
        return TrackedFrame(frame, hands)

    def _remove_black_borders(self, frame):
        """Crop the webcam's black padding, so landmarks span the real picture."""
        cv2 = self._cv2
        if self._probe_left > 0:
            grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            self._brightest = grey if self._brightest is None else cv2.max(self._brightest, grey)
            self._probe_left -= 1
            if self._probe_left == 0:
                cfg = self._config
                self._crop = find_content_box(self._brightest, cfg.border_threshold,
                                              cfg.border_min_fraction)
                self._brightest = None  # nothing from the camera is kept
        if self._crop is None:
            return frame
        x0, y0, x1, y1 = self._crop
        return frame[y0:y1, x0:x1].copy()  # contiguous, as MediaPipe needs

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


def select_pair(hands: Sequence[Hand], max_size_ratio: float,
                aspect: float = 1.0) -> tuple[Hand, Hand] | None:
    """(left, right) when exactly two hands form one person's pair, else None.

    Two-hand gestures (opt-in) need one left and one right hand of similar size;
    anything else, such as a second person's hand, is not a pair, and the frame
    is ignored as before (S3).
    """
    from spark.gestures import measure

    if len(hands) != 2:
        return None
    by_side = {h.handedness.lower(): h for h in hands}
    if set(by_side) != {"left", "right"}:
        return None
    sizes = [measure(h.landmarks, aspect) for h in hands]
    if any(m is None for m in sizes):
        return None
    big = max(m.hand_size for m in sizes)  # type: ignore[union-attr]
    small = min(m.hand_size for m in sizes)  # type: ignore[union-attr]
    if big > small * max_size_ratio:
        return None
    return by_side["left"], by_side["right"]

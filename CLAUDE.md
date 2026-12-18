# CLAUDE.md — Spark

Spark lets a person control their laptop with one hand in front of the
built-in webcam: move, left click, drag and drop, right click, scroll and
system volume. Everything runs **locally**: no server, no accounts, no
telemetry, and camera frames are never saved or sent anywhere.

Targets: 25+ FPS, < 100 ms movement-to-cursor, ordinary laptop CPU.
Platforms: Windows 10/11, macOS (Apple Silicon), Linux X11. 64-bit Python 3.10–3.13.
Non-goals (v1): typing, background service, mobile/web. Two-hand gestures exist only as opt-in zoom (`--two-hands`).

## Stack and gotchas

- **MediaPipe `>=0.10.30,<2`**, Tasks API only:
  `mediapipe.tasks.python.vision.HandLandmarker`, `RunningMode.VIDEO`,
  `detect_for_video(mp.Image, timestamp_ms)`. Timestamps must strictly increase
  (a repeat raises `ValueError`). The legacy `mp.solutions.hands` API is gone: never use it.
- Model: `hand_landmarker.task` (float16/latest) downloaded once into `models/`.
- Frames are flipped horizontally *before* detection, so MediaPipe's
  "Left"/"Right" labels match the user's real hands.
- **OpenCV comes from MediaPipe** (`opencv-contrib-python`). Never add
  `opencv-python` or `opencv-python-headless`.
- Linux needs `libegl1`/`libgles2` for MediaPipe's native library.
- **PyAutoGUI `>=0.9.54,<1`**: `PAUSE = 0` (default 0.1 s makes the cursor lag),
  `FAILSAFE = True` (fail-safe points are all four corners). Windows wheel units:
  notches × 120. Volume via `press('volumeup'/'volumedown')`; on X11 PyAutoGUI has
  no mapping, so we map the XF86 audio keysyms and warn once if unavailable.
  PyAutoGUI crashes on import without a display: import it lazily in `actions.py` only.
- numpy `>=1.26,<3`. Dev: pytest, pip-audit, bandit, pyflakes.

## Structure

```
spark/
  __main__.py      python -m spark
  app.py           main loop, CLI, preview overlay
  hand_tracker.py  model download + integrity, HandLandmarker wrapper, select_hand()
  gestures.py      pure: landmarks -> Gesture, Debouncer, GestureRecognizer
  controller.py    pure: state machine -> Actuator calls, cursor mapping
  filters.py       One Euro filter
  actions.py       Actuator protocol, PyAutoGUIActuator, DryRunActuator
  security.py      RateLimiter, AuditLogActuator, disable_network()
  bindings.py      pure: custom gesture -> action bindings, hotkey allow-list, JSON loading
  config.py        Config dataclass + validate()
tests/             conftest.py (make_hand, FakeClock), test_*.py
```

## Architecture rules

- Only `hand_tracker.py` touches the camera or model; only `actions.py` touches the OS.
  Everything else is pure logic with no I/O.
- The controller depends on the `Actuator` protocol (`screen_size`, `move_to`,
  `mouse_down`, `mouse_up`, `click(button)`, `scroll(notches)`, `volume(up)`, `hotkey(keys)`, `zoom(steps)`),
  never on PyAutoGUI, and takes an injectable `clock` (default `time.monotonic`).
- Per frame: capture → mirror → detect → select exactly one allowed hand → classify
  → debounce → state machine → smooth → actuator → preview.
- All tunable numbers live in `Config`. No magic numbers elsewhere.
- No new dependencies without asking the user first.

## Behaviour summary

- Hand size = |wrist(0) − middle knuckle(9)|; all distance thresholds are divided by it.
- Finger extended = tip further from wrist than its PIP joint. Pointer = index tip (8) by default, or knuckle (5) with `--pointer knuckle`.
- Gestures: MOVE (index), LEFT_PINCH (thumb–index, on 0.28 / off 0.38, reach > 1.1,
  gap ≤ middle gap), RIGHT_PINCH (thumb–middle, closer than index), SCROLL (index+middle),
  VOLUME (index+middle+ring), OPEN_PALM (all four, 1 s toggles lock), FIST (rest).
  Pinches are checked before poses. Debouncer: 3 identical frames.
  Extra poses PINKY (pinky only) and ROCK (index + pinky) do nothing by default.
- Custom gestures (`--gestures FILE`, `--bind G=ACTION`, `--list-gestures`): RIGHT_PINCH,
  SCROLL, VOLUME, FIST, PINKY, ROCK can be bound to scroll / volume / left_click /
  right_click / double_click / none / `hotkey:KEY+KEY` (allow-listed keys, ≤ 4).
  MOVE, LEFT_PINCH and OPEN_PALM are never remappable. One-shot actions fire once
  per hold, 0.6 s cooldown, hotkeys ≤ 2/s, double click counts as 2 clicks.
- States: Locked (start) → Active → Pinching → Dragging. Quick pinch = click on release;
  hold ≥ 0.45 s = drag. Hand lost (after a 0.15 s grace) releases, never clicks.
  Locked: nothing reaches the actuator.
- Cursor: active box x 0.15–0.85, y 0.25–0.80 → screen, clamped 1 px inside the edges,
  One Euro filter (1.2 / 0.01 / 1.0), `move_to` only when the integer position changes.
- Two-hand zoom (opt-in via `--two-hands` or the settings checkbox, saved as `"TWO_HAND_ZOOM": "on"` in gestures.json): both hands LEFT_PINCH ⇒ ZOOM; pinch-to-pinch distance in hand sizes,
  0.3 per step, apart = in (Ctrl+wheel; Cmd +/- on macOS). Not remappable.
- Click rewind: a pinch, or a one-shot click from a pose reached from MOVE, first moves the cursor back to
  where it was `click_rewind_s` (0.25 s) before MOVE ended (folding drags the tip). 0 disables.
- Pointer hold: still within 0.012 (picture fraction) for 1 s ⇒ cursor held until the pointer
  moves > 0.03; then it glides from the held spot (0.25 s). `hold_after_s = 0` disables.

## Security requirements (all mandatory, all tested)

S1 start locked · S2 auto-lock after 30 s without a hand (0 disables) ·
S3 one hand only (`num_hands=2`, >1 allowed hand ⇒ frame ignored); opt-in `--two-hands` accepts only
a left + right pair with sizes within 1.5×, for zoom only (no cursor, ≤ 3 steps/frame, nothing while locked) ·
S4 ≤ 4 clicks/s sliding window, ≤ 10 scroll notches and ≤ 3 volume steps per frame ·
S5 always release the button (exit, Ctrl+C, lock, `finally`, hand loss), hand loss never clicks ·
S6 PyAutoGUI fail-safe on, never move to exact corners ·
S7 SHA-256 model integrity: `--model-sha256` or pin in `models/hand_landmarker.task.sha256` ·
S8 hardened download: HTTPS only (re-checked after redirects), 30 s timeout, 50 MB cap,
`.part` file + atomic rename, partials deleted ·
S9 `--offline` makes network access impossible ·
S10 frames never written to disk/network, camera released in `finally`, `--no-preview` ·
S11 `Config.validate()` lists all errors, exit code 2 ·
S12 optional JSON-lines audit log, 0600, never cursor moves/images ·
S13 least privilege, document macOS permissions ·
S14 bounded deps, pip-audit + bandit clean, every `# nosec` justified on the same line.

## Conventions

- Python 3.10+, `from __future__ import annotations`, type hints on public functions.
- Small functions; comments explain *why*.
- User-facing messages are prefixed `[spark]`; errors go to stderr.
- Exit codes: 0 normal, 1 camera error, 2 configuration / model error.
- Tests never use a camera: `make_hand()` builds synthetic landmarks, `FakeClock` replays time.

## Commands (must pass at the end of every phase)

```bash
python -m pytest -q
python -m pyflakes spark tests
bandit -q -r spark
pip-audit -r requirements.txt
```

## Workflow

Phase by phase, one commit per phase (`feat(phase-N): ...`). Never commit `.venv/`,
`models/`, logs or `__pycache__`. Camera checkpoints are run by the user.

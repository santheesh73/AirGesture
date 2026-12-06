# Spark

Control your computer with **one hand and your built-in webcam**: move the
cursor, click, drag and drop, right click, scroll and change the volume.

- **Fully local.** No server, no account, no telemetry. Camera frames are
  never saved or sent anywhere.
- **Safe by default.** Starts locked, locks itself when you walk away,
  refuses input when a second hand appears, rate-limits clicks and verifies
  the hand model's integrity. See [SECURITY.md](SECURITY.md).
- **Fast.** Targets 25+ FPS and under 100 ms from movement to cursor on an
  ordinary laptop CPU.

---

## 1. Requirements

| | |
|---|---|
| OS | Windows 10/11 (64-bit), macOS 11+ on **Apple Silicon**, Linux with an **X11** session |
| Python | 64-bit **3.10 – 3.13** |
| Hardware | Any webcam, ordinary laptop CPU |

Not supported:
- **Intel Macs**: MediaPipe publishes no Intel-Mac wheel in the supported range.
- **Linux Wayland sessions**: PyAutoGUI cannot move the cursor globally there.
  Choose an "Xorg"/"X11" session on the login screen.

## 2. Install

Download the code, then create a virtual environment inside the project folder.

```bash
git clone https://github.com/santheesh73/AirGesture.git
```

```bash
cd AirGesture
```

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt
```

If PowerShell refuses to run the activate script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `cmd`
and `.venv\Scripts\activate.bat`.

### macOS (Apple Silicon)

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

Then grant the permissions described in [macOS permissions](#macos-permissions).

### Linux (X11)

MediaPipe's native library needs EGL/GLES (Debian/Ubuntu package names shown):

```bash
sudo apt install python3-venv libegl1 libgles2
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

> Do **not** install `opencv-python` or `opencv-python-headless`. MediaPipe
> already brings `opencv-contrib-python`, and the packages clash.

## 3. Run

```bash
python -m spark
```

On the first run Spark downloads the hand model (about 7.5 MB) into
`models/` and pins its SHA-256 hash. Every later start verifies the model
against that hash.

Spark starts **LOCKED**. Hold an **open palm** towards the camera for
**1 second** to unlock. The progress bar under the status bar shows the hold.

Try it safely first, without moving the real mouse:

```bash
python -m spark --dry-run
```

### Desktop shortcut (Windows)

After installing, create a **Spark - Hand Gesture Control** shortcut on your
desktop by running this once in PowerShell from the project folder:

```bash
powershell -ExecutionPolicy Bypass -File scripts\create-desktop-shortcut.ps1
```

Double-click the shortcut to start Spark. No activation step is needed, and
the console window starts minimised in the taskbar (open it to see Spark's
messages). To start Spark with Windows, copy the shortcut into the folder that
`Win + R` → `shell:startup` opens.

### Mini preview

By default the preview is a small window that stays **on top of other
applications** in the bottom-right corner, so you can work in any app while
seeing the camera. To move it:

- **Drag** it by its title bar to any spot.
- Press **C** while the preview is selected to jump it to the next corner
  (bottom-right → bottom-left → top-left → top-right).
- Choose the starting corner with `--corner`, for example `--corner top-left`.
 For a normal-size
window use `--full-preview`.

Some webcams pad their picture with black bars. Spark detects them during the
first half second and crops them away, so the grey active box covers the real
picture and you can reach every edge of the screen. Use `--no-crop` to keep
the bars.

### Stopping

- Press `Q` or `Esc` in the preview window, or close the window.
- Press `Ctrl+C` in the terminal.
- **Emergency stop:** slam the real mouse into any screen corner. PyAutoGUI's
  fail-safe stops Spark immediately, and a held button is released.

## 4. Gestures

Hold your hand inside the grey **active box** in the preview. The box is
mapped onto the whole screen, so small hand movements cover the whole display.

| Gesture | Pose | Action |
|---|---|---|
| **Move** | Only the index finger up | Moves the cursor. The orange circle (index fingertip; `--pointer knuckle` for the knuckle) is the pointer. |
| **Left click** | Touch thumb tip to index tip, release within 0.45 s | Left click, on release |
| **Drag** | Touch thumb to index tip and **hold** ≥ 0.45 s | Mouse button down; move your hand to drag; open the pinch to drop |
| **Right click** | Touch thumb tip to **middle** fingertip | Right click (at most one per 0.6 s) |
| **Scroll** | Index + middle fingers up | Move your hand up to scroll up, down to scroll down |
| **Volume** | Index + middle + ring up | Move your hand up for louder, down for quieter |
| **Lock / unlock** | All four fingers up (open palm), hold 1 s | Toggles the lock |
| **Rest** | Fist | Does nothing: use it to reposition your hand |
| *Pinky* | Only the pinky up | Nothing by default: bind it to an action (see below) |
| *Rock* | Index + pinky up | Nothing by default: bind it to an action (see below) |

While you pinch, the cursor **freezes** so the click lands exactly where you aimed.

The preview shows:
- the state (LOCKED / ACTIVE / PINCHING / DRAGGING)
- the recognised gesture (and its custom action, if one is bound) and the FPS
- "More than one hand - ignored" or "Hand not allowed - ignored"
- the footer "Processed locally - nothing saved"

`P` locks immediately.

### Custom gestures

You can change what most poses do, and bind keyboard shortcuts to them.

| Kind | Gestures |
|---|---|
| **Remappable** | `RIGHT_PINCH`, `SCROLL`, `VOLUME`, `FIST`, `PINKY`, `ROCK` |
| **Fixed** | `MOVE` (cursor), `LEFT_PINCH` (click and drag) and `OPEN_PALM` (lock). These stay fixed so no binding can weaken the safety features. |

Actions you can bind:

| Action | Effect |
|---|---|
| `scroll`, `volume` | Driven by moving your hand up and down, like the built-in poses |
| `left_click`, `right_click`, `double_click` | One click (or a double click) each time you make the pose |
| `hotkey:KEY+KEY` | A keyboard shortcut of up to 4 keys, for example `hotkey:ctrl+c`, `hotkey:alt+tab` or `hotkey:ctrl+shift+t` |
| `none` | Do nothing |

Keys you can use in a shortcut:

| Group | Keys |
|---|---|
| Letters and digits | `a`–`z`, `0`–`9` |
| Function keys | `f1`–`f12` |
| Modifiers | `ctrl`, `shift`, `alt`, `win`, `command`, `option` |
| Editing | `tab`, `enter`, `esc`, `space`, `backspace`, `delete`, `insert` |
| Navigation | arrow keys (`left`, `right`, `up`, `down`), `home`, `end`, `pageup`, `pagedown` |
| Media | `printscreen`, `playpause`, `nexttrack`, `prevtrack`, `volumemute` |

Typing text and launching programs are deliberately not possible.

Put your bindings in a JSON file (see [`gestures.example.json`](gestures.example.json)):

```json
{ "ROCK": "hotkey:alt+tab", "PINKY": "double_click" }
```

```bash
python -m spark --gestures my-gestures.json
```

Or bind gestures on the command line; `--bind` overrides the file:

```bash
python -m spark --bind ROCK=hotkey:ctrl+c --bind PINKY=double_click
```

Check what is active without starting the camera:

```bash
python -m spark --gestures my-gestures.json --list-gestures
```

How bindings behave:
- A one-shot action fires **once per pose**: lower your hand or change pose to fire it again.
- The same pose has a 0.6 s cooldown between firings.
- Shortcuts are capped at 2 per second, and clicks (including the two of a
  double click) at 4 per second.
- Nothing fires while Spark is locked.
- With `--audit-log`, every shortcut is logged by its key names.
- **Bind only shortcuts you'd be happy for anyone in front of your unlocked
  camera to trigger.**

## 5. Command-line options

| Flag | Meaning |
|---|---|
| `--camera N` | Camera index (default 0). Try 1 or 2 with an external webcam. |
| `--dry-run` | Print clicks, scrolls and volume steps instead of performing them |
| `--no-preview` | No window, e.g. while screen sharing. Stop with `Ctrl+C`. The `P` key needs the window, so lock with an open palm. |
| `--min-cutoff F` | One Euro smoothing (default 1.2). Lower = steadier but laggier. |
| `--beta F` | One Euro speed response (default 0.01). Higher = less lag on fast moves. |
| **Custom gestures** | |
| `--gestures FILE` | Load gesture bindings from a JSON file |
| `--bind GESTURE=ACTION` | Bind one gesture; repeat it for several; overrides `--gestures` |
| `--list-gestures` | Show the active bindings and the allowed actions and keys, then exit |
| **Security** | |
| `--start-active` | Start unlocked (default: start locked) |
| `--hand any\|left\|right` | Only this hand may control the computer |
| `--auto-lock SECONDS` | Lock after this long without a hand (default 30; `0` disables) |
| `--offline` | Never touch the network. Fails clearly if the model is not downloaded yet. |
| `--model-sha256 HEX` | Refuse to start unless the model has exactly this SHA-256 |
| `--audit-log PATH` | Append a minimal JSON-lines log of clicks, drags, scrolls, volume and lock events. Cursor moves and images are never logged. The file is created with `0600` permissions. |

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Normal exit |
| `1` | Camera error |
| `2` | Configuration, model or integrity error |

Every message starts with `[spark]`, and errors go to stderr.

## 6. Tuning tips

- **Cursor shakes when the hand is still:** lower `--min-cutoff` (for example `0.8`).
- **Cursor lags behind fast moves:** raise `--beta` (for example `0.03`).
- **Can't reach a screen edge:** keep your hand inside the grey box. The box
  is deliberately smaller than the camera view, so the edges are easy to reach.
- **Pinch flickers or clicks by accident:** light your hand evenly from the
  front, keep the palm facing the camera, and sit about 40–80 cm away.
- **Double-clicking by pinching twice is too slow:** bind a pose to
  `double_click`, for example `--bind PINKY=double_click`.
- **Clicks feel late:** a gesture must be stable for 3 frames (about 0.1 s)
  before it counts, which filters out flicker.
- **Low FPS:** close other apps that use the camera, add light (dark scenes
  lower the camera's frame rate), and use `--no-preview`.
- Every threshold (pinch distances, hold times, box, rate limits) lives in
  [`spark/config.py`](spark/config.py) and is range-checked at startup.

## 7. Platform notes

### macOS permissions

macOS asks for two permissions the first time. Grant them to the app you
start Spark from, such as Terminal or iTerm, not to Python:

1. **Camera**: System Settings → Privacy & Security → Camera.
2. **Accessibility**, so the app can move the mouse: System Settings →
   Privacy & Security → Accessibility.

Restart the terminal after granting them. **Revoke both when you stop using
Spark**: they apply to everything run from that terminal.

### Windows

- Scroll amounts are converted to Windows wheel units (120 per notch) automatically.
- If the camera does not open, close other apps that use it (Teams, Zoom, the
  Camera app) and check Settings → Privacy & security → Camera →
  "Let desktop apps access your camera".

### Linux

- X11 only (see Requirements). Spark warns when it detects Wayland.
- Volume uses the XF86 audio keys. If your desktop does not handle them,
  Spark warns once and carries on without volume control.

## 8. Architecture

```
            ┌──────────────────────── spark/app.py (main loop, CLI, preview) ───────────────────────┐
 webcam ──► │ hand_tracker.py           gestures.py               controller.py            actions.py │ ──► mouse /
            │ capture → mirror →        classify (pinch first,    state machine            PyAutoGUI   │     volume
            │ HandLandmarker (VIDEO) →  hysteresis) → Debouncer → LOCKED/ACTIVE/            or DryRun    │
            │ select_hand (S3)                                     PINCHING/DRAGGING →                  │
            │                                                      filters.py (One Euro) ──►            │
            └──────────────────────────────────────────────────────────────────────────────────────────┘
              ▲ only module touching           pure logic, no I/O                ▲ only module
                camera + model                 (fully unit-tested)                 touching the OS

 security.py: RateLimiter (used by controller) · AuditLogActuator (wraps any Actuator) · disable_network (--offline)
 config.py:   every tunable number + validate()
```

Per frame: capture → mirror → detect hands → select exactly one allowed hand
→ classify → debounce → state machine → smooth → actuator → preview.

The controller depends only on the `Actuator` protocol (`screen_size`,
`move_to`, `mouse_down`, `mouse_up`, `click`, `scroll`, `volume`) and on an
injectable clock. That lets the tests replay whole sessions without a camera
or a real mouse.

## 9. Development

```bash
python -m pip install -r requirements-dev.txt
```

```bash
python -m pytest -q
```

```bash
python -m pyflakes spark tests
```

```bash
bandit -q -r spark
```

```bash
pip-audit -r requirements.txt
```

The tests use synthetic hands (`make_hand()` in `tests/conftest.py`) and a
`FakeClock`. They never open the camera, touch the network or move the mouse.

### Supply chain: hash-locked install

`requirements.txt` uses bounded version ranges. For a reproducible install
where pip refuses any file whose hash it doesn't know, compile a lock file
with [pip-tools](https://pip-tools.readthedocs.io/). Do this on each OS you
deploy to, because the wheels differ per platform:

```bash
python -m pip install pip-tools
```

```bash
pip-compile --generate-hashes --output-file requirements.lock requirements.txt
```

```bash
python -m pip install --require-hashes -r requirements.lock
```

Run `pip-audit -r requirements.lock` after every lock refresh.

## 10. Verifying on your machine

Run these checks once after installing. They match the camera checkpoints of
the build plan.

1. **Tracking:** `python -m spark --dry-run`. Your hand skeleton appears,
   and the FPS reads 20 or more.
2. **Gestures:** in the same run, check that the status bar shows MOVE,
   LEFT_PINCH, RIGHT_PINCH, SCROLL, VOLUME, OPEN_PALM and FIST for each pose.
3. **Cursor:** `python -m spark`. Unlock with an open palm, then hover over
   an icon. The cursor should stay steady.
4. **Actions:** open a folder (pinch twice quickly), drag a file (pinch and
   hold), scroll a web page, right-click the desktop, change the volume.
5. **Security:**
   - [ ] The app starts LOCKED and nothing moves until you hold an open palm.
   - [ ] Showing a second hand stops all input ("More than one hand - ignored").
   - [ ] Walking away for 30 s locks it (the status bar shows LOCKED).
   - [ ] Closing the window mid-drag releases the mouse button.
   - [ ] Appending a byte to `models/hand_landmarker.task` blocks startup
     (exit code 2). Restore the file by deleting both `models/` files and
     starting online again.
   - [ ] Run with `--offline` after renaming the model file: it fails clearly with exit code 2.
   - [ ] Ten rapid pinches produce at most 4 clicks per second. Check this
     with `--dry-run`, or with `--audit-log audit.jsonl`.

## License

[Boost Software License 1.0](LICENSE)

<div align="center">

# ✋ Spark

### Control your computer with one hand and your webcam.

Move the cursor, click, drag and drop, right click, scroll and change the volume,
all without touching the mouse. **Fully local. Nothing leaves your machine.**

[![CI](https://github.com/santheesh73/AirGesture/actions/workflows/ci.yml/badge.svg)](https://github.com/santheesh73/AirGesture/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%E2%80%93%203.13-3776AB?logo=python&logoColor=white)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20X11-555)
![Privacy](https://img.shields.io/badge/privacy-100%25%20local-2ea44f)
[![License](https://img.shields.io/badge/license-BSL--1.0-blue)](LICENSE)

[Install](#-installation) ·
[Gestures](#-gestures) ·
[Mini preview](#-the-mini-preview) ·
[Custom gestures](#-custom-gestures) ·
[Options](#%EF%B8%8F-command-line-options) ·
[Troubleshooting](#-troubleshooting) ·
[Security](SECURITY.md)

</div>

---

## ✨ Highlights

| | |
|---|---|
| 🖐️ **Natural gestures** | Point to move, pinch to click, hold the pinch to drag. Two fingers scroll, three change the volume. |
| 🪟 **Works alongside your apps** | A small always-on-top camera preview sits in a screen corner while you work in any application. |
| 🎛️ **Customisable** | Map poses to clicks, scrolling, volume or keyboard shortcuts such as `alt+tab`. |
| 🔒 **Safe by default** | Starts locked, locks itself when you leave, ignores a second hand, rate-limits clicks and checks the hand model's integrity. |
| 🕵️ **Private** | No server, no account, no telemetry. Camera frames are never saved or sent anywhere. |
| ⚡ **Fast** | 25+ FPS and under 100 ms from movement to cursor on an ordinary laptop CPU. |

---

## 📦 Installation

### Requirements

| | |
|---|---|
| **OS** | Windows 10/11 (64-bit) · macOS 11+ on Apple Silicon · Linux with an **X11** session |
| **Python** | 64-bit **3.10, 3.11, 3.12 or 3.13** (not 3.14) |
| **Hardware** | Any webcam and an ordinary laptop CPU |

Intel Macs and Linux Wayland sessions are not supported: MediaPipe ships no
Intel-Mac build, and PyAutoGUI cannot move the cursor on Wayland. On Linux,
choose an "Xorg" or "X11" session on the login screen.

<details open>
<summary><b>🪟 Windows</b></summary>

<br>

**1. Install the tools (once).**

- **Python** from [python.org](https://www.python.org/downloads/windows/).
  In the installer, tick **"Add python.exe to PATH"**.
- **Git** from [git-scm.com](https://git-scm.com/download/win), with the default options.

**2. Open PowerShell.** Press **Start**, type `PowerShell` and open it
normally, **not** "Run as administrator". It starts in your home folder,
which is where Spark will live.

**3. Download Spark.**

```powershell
git clone https://github.com/santheesh73/AirGesture.git
```

```powershell
cd AirGesture
```

**4. Create a private Python environment and install the requirements.**

```powershell
py -3.12 -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt
```

If you have a different supported Python version, use it instead of `3.12`.
If PowerShell says *running scripts is disabled*, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

**5. Create the desktop shortcut.**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\create-desktop-shortcut.ps1
```

You now have **Spark - Hand Gesture Control** on your desktop.
**From now on, just double-click it**: no PowerShell needed.

> 💡 To start Spark whenever Windows starts, press `Win + R`, type
> `shell:startup`, and copy the shortcut into the folder that opens.

</details>

<details>
<summary><b>🍎 macOS (Apple Silicon)</b></summary>

<br>

```bash
git clone https://github.com/santheesh73/AirGesture.git
```

```bash
cd AirGesture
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

Then grant the two permissions in [macOS permissions](#macos-permissions).

</details>

<details>
<summary><b>🐧 Linux (X11)</b></summary>

<br>

MediaPipe needs EGL/GLES (Debian/Ubuntu package names shown):

```bash
sudo apt install git python3-venv libegl1 libgles2
```

```bash
git clone https://github.com/santheesh73/AirGesture.git
```

```bash
cd AirGesture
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

</details>

> ⚠️ Do **not** install `opencv-python` or `opencv-python-headless`.
> MediaPipe already brings `opencv-contrib-python`, and the packages clash.

---

## 🚀 Quick start

**Windows:** double-click **Spark - Hand Gesture Control** on your desktop.

**Any OS:** in the `AirGesture` folder, with the environment activated:

```bash
python -m spark
```

1. **First run only:** Spark downloads the hand model (about 7.5 MB) and pins
   its SHA-256 hash. Every later start checks the model against it.
2. Spark starts **🔴 LOCKED**. Hold an **open palm 🖐️** towards the camera for
   **1 second** to unlock. A bar fills up while you hold.
3. Point with your **index finger ☝️** to move the cursor. Keep your hand
   inside the **grey box**: it maps onto your whole screen.

Want to try it without moving the real mouse first?

```bash
python -m spark --dry-run
```

### Stopping

| How | |
|---|---|
| Close the preview window | Or press `Q` / `Esc` while it is selected |
| `Ctrl+C` | In the terminal |
| 🚨 **Emergency stop** | Push the real mouse into any screen corner. Spark stops at once and releases any held button. |

### Updating

```bash
git pull
```

```bash
python -m pip install -r requirements.txt
```

---

## 🖐️ Gestures

| Gesture | Pose | Action |
|---|---|---|
| ☝️ **Move** | Only the index finger up | Moves the cursor. The orange circle on your fingertip is the pointer. |
| 🤏 **Left click** | Touch thumb to index tip, release within 0.45 s | Left click, on release |
| 🤏 **Drag** | Touch thumb to index tip and **hold** | Mouse button down; move to drag; open the pinch to drop |
| 👌 **Right click** | Touch thumb to **middle** fingertip | Right click |
| ✌️ **Scroll** | Index + middle fingers up | Move your hand up or down to scroll |
| 🤟 **Volume** | Index + middle + ring up | Move your hand up for louder, down for quieter |
| 🖐️ **Lock / unlock** | Open palm, hold 1 s | Toggles the lock |
| ✊ **Rest** | Fist | Nothing: use it to reposition your hand |
| *Pinky* | Only the pinky up | Nothing by default; [bind it](#-custom-gestures) |
| 🤘 *Rock* | Index + pinky up | Nothing by default; [bind it](#-custom-gestures) |

While you pinch, the cursor **freezes**, so the click lands where you aimed.
Press `P` in the preview to lock immediately.

---

## 🪟 The mini preview

By default the camera preview is a small window that **stays on top of other
applications**, so you can work anywhere while seeing your hand.

```
┌─ Spark ──────────────────────────┐
│ ACTIVE   MOVE              30 FPS │  ← state and current gesture
├──────────────────────────────────┤
│      ┌──────────────────┐        │
│      │   grey box  ☝️   │        │  ← the box maps onto your screen
│      └──────────────────┘        │
└──────────────────────────────────┘
```

| State colour | Meaning |
|---|---|
| 🔴 **LOCKED** | Nothing reaches your computer |
| 🟢 **ACTIVE / PINCHING** | Spark is controlling the mouse |
| 🟠 **DRAGGING** | The mouse button is held down |

**Moving it:**

- **Drag** it by its title bar, anywhere.
- Press **`C`** while it is selected to jump to the next corner
  (bottom-right → bottom-left → top-left → top-right).
- Choose the starting corner with `--corner top-left` (or `top-right`,
  `bottom-left`, `bottom-right`).
- Prefer a normal-size window? Use `--full-preview`.

**The grey box** has your screen's shape, so the cursor moves equally far
sideways and up/down. Shift it with `--box-shift` (positive = down,
for example `0.05`). Webcams that pad their picture with black bars are
handled automatically: Spark crops the bars in the first half second
(`--no-crop` turns this off).

---

## 🎛️ Custom gestures

Change what six poses do. Moving, the left pinch and the open palm always stay
the same, so no binding can weaken the safety features.

**Remappable:** `RIGHT_PINCH` · `SCROLL` · `VOLUME` · `FIST` · `PINKY` · `ROCK`

| Action | Effect |
|---|---|
| `left_click` · `right_click` · `double_click` | One click (or a double click) each time you make the pose |
| `scroll` · `volume` | Driven by moving your hand up and down |
| `hotkey:KEY+KEY` | A shortcut of up to 4 keys, e.g. `hotkey:ctrl+c`, `hotkey:alt+tab`, `hotkey:win+d` |
| `none` | Do nothing |

### 1. Write your bindings

Create `my-gestures.json` in the `AirGesture` folder
(see [`gestures.example.json`](gestures.example.json)):

```json
{
  "ROCK": "hotkey:alt+tab",
  "PINKY": "hotkey:ctrl+c",
  "FIST": "hotkey:ctrl+v",
  "RIGHT_PINCH": "right_click"
}
```

### 2. Check them

```bash
python -m spark --gestures my-gestures.json --list-gestures
```

This prints every binding and the allowed keys without starting the camera.
Mistakes are all listed at once, and Spark refuses to start until they are fixed.

### 3. Use them

```bash
python -m spark --gestures my-gestures.json
```

On Windows, right-click the desktop shortcut → **Properties**, and add the
option to the end of **Target**: `-m spark --gestures my-gestures.json`.

You can also bind on the command line; `--bind` overrides the file:

```bash
python -m spark --bind ROCK=hotkey:alt+tab --bind PINKY=double_click
```

<details>
<summary><b>Allowed keys</b></summary>

<br>

| Group | Keys |
|---|---|
| Letters and digits | `a`–`z`, `0`–`9` |
| Function keys | `f1`–`f12` |
| Modifiers | `ctrl`, `shift`, `alt`, `win`, `command`, `option` |
| Editing | `tab`, `enter`, `esc`, `space`, `backspace`, `delete`, `insert` |
| Navigation | `left`, `right`, `up`, `down`, `home`, `end`, `pageup`, `pagedown` |
| Media | `printscreen`, `playpause`, `nexttrack`, `prevtrack`, `volumemute` |

Typing text and launching programs are deliberately not possible.

</details>

**How bindings behave:** a one-shot action fires **once per pose** (change pose
to fire again), with a 0.6 s cooldown. Shortcuts are capped at 2 per second
and clicks at 4 per second. Nothing fires while Spark is locked.
**Bind only shortcuts you'd be happy for anyone in front of your unlocked
camera to trigger.**

---

## ⚙️ Command-line options

Combine any of these, for example
`python -m spark --corner top-left --gestures my-gestures.json`.

| Option | Meaning |
|---|---|
| **Preview** | |
| `--corner CORNER` | Mini preview corner: `bottom-right` (default), `bottom-left`, `top-left`, `top-right` |
| `--full-preview` | Normal-size window instead of the mini preview |
| `--no-preview` | No window (e.g. while screen sharing). Stop with `Ctrl+C`. |
| **Pointer** | |
| `--pointer tip\|knuckle` | What the cursor follows. `knuckle` is steadier when pinching to click. |
| `--box-shift F` | Move the grey box down (positive) or up (negative), e.g. `0.05` |
| `--no-crop` | Keep the webcam's black borders |
| `--min-cutoff F` | Smoothing (default 1.2). Lower = steadier but laggier. |
| `--beta F` | Speed response (default 0.01). Higher = less lag on fast moves. |
| `--camera N` | Camera index (default 0). Try `1` for an external webcam. |
| `--dry-run` | Print actions instead of performing them |
| **Custom gestures** | |
| `--gestures FILE` | Load bindings from a JSON file |
| `--bind GESTURE=ACTION` | Bind one gesture (repeatable; overrides `--gestures`) |
| `--list-gestures` | Show bindings and allowed keys, then exit |
| **Security** | |
| `--start-active` | Start unlocked (default: locked) |
| `--hand any\|left\|right` | Only this hand may control the computer |
| `--auto-lock SECONDS` | Lock after this long without a hand (default 30; `0` disables) |
| `--offline` | Never touch the network; fails clearly if the model is missing |
| `--model-sha256 HEX` | Refuse to start unless the model has exactly this SHA-256 |
| `--audit-log PATH` | Minimal JSON-lines log of clicks, drags, scrolls, volume and locks. Never cursor moves or images. Created with `0600` permissions. |

Exit codes: `0` normal · `1` camera error · `2` configuration, model or
integrity error. Every message starts with `[spark]`; errors go to stderr.

---

## 🩺 Troubleshooting

<details>
<summary><b>The cursor shakes or lags</b></summary>

- Shakes when your hand is still: lower `--min-cutoff` (e.g. `0.8`).
- Lags on fast moves: raise `--beta` (e.g. `0.03`).

</details>

<details>
<summary><b>I can't reach the top or bottom of the screen</b></summary>

Keep your whole hand in the camera view. Move the grey box with `--box-shift`:
positive moves it down (easier to reach the top), negative moves it up.

</details>

<details>
<summary><b>Clicks land slightly off target</b></summary>

Your fingertip moves as you pinch. Use `--pointer knuckle`: the knuckle stays
still during a pinch.

</details>

<details>
<summary><b>Gestures flicker or click by accident</b></summary>

Light your hand evenly from the front, keep your palm facing the camera, and
sit about 40–80 cm away. A gesture must be stable for 3 frames (about 0.1 s)
before it counts.

</details>

<details>
<summary><b>The camera doesn't open</b></summary>

Close other apps using it (Teams, Zoom, the Camera app). On Windows, check
Settings → Privacy & security → Camera → "Let desktop apps access your
camera". With an external webcam, try `--camera 1`.

</details>

<details>
<summary><b>PowerShell: "The module '.venv' could not be loaded"</b></summary>

You are in the wrong folder (often `C:\WINDOWS\system32`). Run `cd $HOME\AirGesture`
first, and activate with `.\.venv\Scripts\Activate.ps1` (note the leading `.\`).

</details>

<details>
<summary><b>Low FPS</b></summary>

Close other apps using the camera and add light: dark scenes lower the
camera's frame rate. `--no-preview` saves a little more.

</details>

### macOS permissions

macOS asks for two permissions the first time. Grant them to the app you start
Spark from (Terminal, iTerm…), not to Python:

1. **Camera**: System Settings → Privacy & Security → Camera.
2. **Accessibility**, to move the mouse: System Settings → Privacy & Security → Accessibility.

Restart the terminal afterwards. **Revoke both when you stop using Spark**:
they apply to everything run from that terminal.

### Linux

Volume uses the XF86 audio keys. If your desktop doesn't handle them, Spark
warns once and carries on without volume control. Spark warns when it
detects Wayland.

---

## 🔒 Privacy and security

- **Local only.** The single network request is the one-time model download,
  over HTTPS with a size cap and SHA-256 pinning. `--offline` blocks the
  network entirely.
- **No recording.** Camera frames live in memory for one frame and are never
  written to disk or sent anywhere.
- **Safe defaults.** Starts locked · locks after 30 s without a hand ·
  ignores frames with two hands · at most 4 clicks per second · always
  releases a held button · never moves to an exact screen corner.

Details and the full threat model: [SECURITY.md](SECURITY.md).

---

## 🏗️ Architecture

```
 webcam ─► hand_tracker ─► gestures ─► controller ─► actions ─► mouse / keys / volume
           capture,        classify,   state machine,  PyAutoGUI
           crop, mirror,   debounce    One Euro filter  (or dry run)
           detect, pick 1
           hand
```

| Module | Role |
|---|---|
| `app.py` | Main loop, command line, preview window |
| `hand_tracker.py` | The only module touching the camera and model |
| `gestures.py` | Pure: landmarks → gesture, debouncing |
| `controller.py` | Pure: state machine, cursor mapping |
| `filters.py` | One Euro smoothing filter |
| `actions.py` | The only module touching the OS |
| `security.py` | Rate limits, audit log, network kill-switch |
| `bindings.py` | Custom gesture bindings and the hotkey allow-list |
| `config.py` | Every tunable number, range-checked at start-up |

The controller depends only on an `Actuator` protocol and an injectable clock,
so the tests replay whole sessions without a camera or a real mouse.

---

## 🧑‍💻 Development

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
`FakeClock`: they never open the camera, touch the network or move the mouse.
CI runs all four checks on Windows, macOS and Linux.

<details>
<summary><b>Hash-locked install (supply chain)</b></summary>

<br>

`requirements.txt` uses bounded version ranges. For a reproducible install
where pip refuses any file whose hash it doesn't know, compile a lock file with
[pip-tools](https://pip-tools.readthedocs.io/) on each OS you use:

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

</details>

<details>
<summary><b>Manual verification checklist</b></summary>

<br>

1. **Tracking:** `python -m spark --dry-run` shows your hand skeleton at 20+ FPS.
2. **Gestures:** the status bar shows each gesture as you make it.
3. **Cursor:** unlock and hover over an icon: the cursor stays steady.
4. **Actions:** open a folder (pinch twice), drag a file, scroll a page,
   right-click the desktop, change the volume.
5. **Security:**
   - [ ] Starts LOCKED; nothing moves until you hold an open palm.
   - [ ] A second hand stops all input.
   - [ ] Walking away for 30 s locks it.
   - [ ] Closing the window mid-drag releases the mouse button.
   - [ ] A modified `models/hand_landmarker.task` blocks startup (exit code 2).
   - [ ] `--offline` without the model fails clearly (exit code 2).
   - [ ] Ten rapid pinches give at most 4 clicks per second (`--dry-run`).

</details>

---

<div align="center">

Released under the [Boost Software License 1.0](LICENSE).

</div>

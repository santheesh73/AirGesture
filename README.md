<div align="center">

# ✋ Spark

### Control your computer with one hand and your webcam.

Move the cursor, click, drag and drop, right click, scroll, change the volume
and zoom with both hands, all without touching the mouse. **Fully local. Nothing leaves your machine.**

[![CI](https://github.com/santheesh73/AirGesture/actions/workflows/ci.yml/badge.svg)](https://github.com/santheesh73/AirGesture/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%E2%80%93%203.13-3776AB?logo=python&logoColor=white)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20X11-555)
![Privacy](https://img.shields.io/badge/privacy-100%25%20local-2ea44f)
[![License](https://img.shields.io/badge/license-BSL--1.0-blue)](LICENSE)

[Install](#-installation) ·
[Use](#-using-spark) ·
[Gestures](#-gestures) ·
[Two-hand zoom](#-two-hand-zoom-opt-in) ·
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
| 🖐️ **Natural gestures** | Point to move, pinch to click, hold the pinch to drag. Two fingers scroll, three change the volume. Pinch with both hands to zoom (opt-in). |
| 🪟 **Works alongside your apps** | A small always-on-top camera preview sits in a screen corner while you work in any application. |
| 🎛️ **Customisable** | A settings window, one click away in the preview, maps poses to clicks, scrolling, volume or shortcuts such as `alt+tab`. Changes apply instantly. |
| 🔒 **Safe by default** | Starts locked, locks itself when you leave, ignores a second hand unless you turn on two-hand zoom, rate-limits clicks and checks the hand model's integrity. |
| 🕵️ **Private** | No server, no account, no telemetry. Camera frames are never saved or sent anywhere. |
| ⚡ **Fast** | 25+ FPS and under 100 ms from movement to cursor on an ordinary laptop CPU. |

---

## 📦 Installation

### 🪟 Windows: 3 steps, no typing

**1. Install Python** (skip if you already have it)

Download **Python 3.12** from [python.org](https://www.python.org/downloads/windows/)
and run the installer. On the first screen, **tick "Add python.exe to PATH"**,
then click *Install Now*.

**2. Download Spark**

On this page, click the green **`<> Code`** button → **Download ZIP**.
Right-click the downloaded file → **Extract All** → **Extract**.

**3. Run the installer**

Open the extracted folder and **double-click `install.bat`**.
Wait until it says **Done!** (a few minutes the first time).

**That's it.** 🎉 You now have two shortcuts on your desktop:

| Shortcut | What it does |
|---|---|
| **Spark - Hand Gesture Control** | Starts Spark |
| **Spark Settings** | Opens the gesture settings window |

> 💡 If Windows shows *"Windows protected your PC"*, click **More info** →
> **Run anyway**. The installer only sets up Spark inside its own folder.

<details>
<summary><b>🍎 macOS (Apple Silicon) and 🐧 Linux (X11)</b></summary>

<br>

1. Install Python 3.12 (macOS: from [python.org](https://www.python.org/downloads/macos/);
   Linux: your package manager, plus `sudo apt install libegl1 libgles2 python3-venv`).
2. Download Spark: green **`<> Code`** button → **Download ZIP**, then unzip it.
3. Open a terminal in the Spark folder and run:

```bash
bash install.sh
```

Start Spark with:

```bash
.venv/bin/python -m spark
```

On macOS, also grant the two [permissions](#macos-permissions).
Linux needs an **X11** session (choose "Xorg" on the login screen), not Wayland.

</details>

**Works on:** Windows 10/11 (64-bit) · macOS 11+ on Apple Silicon · Linux X11 ·
Python 3.10 – 3.13 · any webcam.

---

## 🚀 Using Spark

1. **Start it:** double-click **Spark - Hand Gesture Control** on your desktop.
   A small camera window appears in the bottom-right corner.
2. **Unlock it:** Spark starts **🔴 LOCKED**. Hold an **open palm 🖐️** to the
   camera for **1 second** until it turns 🟢 **ACTIVE**.
3. **Point** with your **index finger ☝️** to move the cursor, and **pinch 🤏**
   to click. All gestures are [below](#%EF%B8%8F-gestures).
4. **Customise** anytime: click **Settings** in the preview's bar.

The first start downloads the hand model (about 7.5 MB), so you need internet
once.

### Updating

Download the ZIP again, extract it, and double-click `install.bat` in the new
folder. It replaces the desktop shortcut automatically.

<details>
<summary>Using Git instead?</summary>

<br>

Close Spark, then in the Spark folder:

```bash
git checkout main
```

```bash
git pull
```

Then run `install.bat` (Windows) or `bash install.sh` (macOS/Linux) again.

If `git pull` says **"divergent branches"** or **"unrelated histories"**, your
copy predates a one-time history cleanup. Make it match GitHub instead
(your `gestures.json`, `.venv` and shortcuts are kept, but your own edits to
Spark's files are discarded, so run `git stash -u` first to keep them):

```bash
git fetch origin
```

```bash
git reset --hard origin/main
```

</details>

### Stopping

| How | |
|---|---|
| Close the preview window | Or press `Q` / `Esc` while it is selected |
| Close the console | The minimised **Spark** window in the taskbar |
| 🚨 **Emergency stop** | Push the real mouse into any screen corner. Spark stops at once and releases any held button. |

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
| 🙌 **Zoom** *(opt-in)* | Pinch with **both** hands, then spread or close them | Zoom in / out; [turn it on](#-two-hand-zoom-opt-in) |

While you pinch, the cursor **freezes**, so the click lands where you aimed. A click made by
changing pose (pinch, or a fist bound to a click) also goes back to where you were pointing
just before, so the finger sliding as you fold it doesn't move the click.

### 🙌 Two-hand zoom (opt-in)

Turn it on in the **[settings window](#the-easy-way-the-settings-window)**:
tick **Turn on two-hand zoom** and click **Save**. A running Spark picks it up
within a second. (Or start Spark with `--two-hands`.) Then:

1. Raise **both hands** and **pinch** with each (thumb to index tip).
2. **Spread them apart** to zoom in, **bring them together** to zoom out.
3. Open the pinches to stop. The bar shows `ZOOM` while zooming.

It zooms like Ctrl + mouse wheel (Command + / − on macOS), so it works in
browsers, maps, photos and documents. For safety, only one person's left +
right pair counts: two right hands, or hands of very different sizes, are
still ignored, and nothing happens while Spark is locked.

**Pointer hold:** rest your finger in one spot for **1 second** and the cursor
holds still there: the yellow circle fills in and the bar shows `(HOLD)`.
Trembling or pinching can't nudge it. Move your finger clearly to carry on;
the cursor glides on from where it was held instead of jumping.
Press `P` in the preview to lock immediately.

---

## 🪟 The mini preview

By default the camera preview is a small window that **stays on top of other
applications**, so you can work anywhere while seeing your hand.

<p align="center"><img src="docs/mini-preview.png" alt="Spark mini preview with the Settings button" width="400"></p>

The bar shows the **state**, the **gesture** you are making (and its custom
action), the frame rate and the **Settings** button. The grey box maps onto
your whole screen.

| State colour | Meaning |
|---|---|
| 🔴 **LOCKED** | Nothing reaches your computer |
| 🟢 **ACTIVE / PINCHING** | Spark is controlling the mouse |
| 🟠 **DRAGGING** | The mouse button is held down |

**Keys** (click the preview first so it receives them):

| Key | Action |
|---|---|
| `S` | Open the settings window (same as the **Settings** button) |
| `C` | Jump to the next corner: bottom-right → bottom-left → top-left → top-right |
| `P` | Lock immediately |
| `Q` / `Esc` | Quit Spark |

**Moving it:**

- **Drag** it by its title bar, anywhere, or press `C`.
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

### The easy way: the settings window

- Click **Settings** in the mini preview's bar (or press **S** while it is selected), or
- **Windows:** double-click **Spark Settings** on your desktop, or
- **Any OS:** run `python -m spark --settings`.

<p align="center"><img src="docs/settings-window.png" alt="Spark gesture settings window" width="640"></p>

1. Pick an action for each gesture from its drop-down.
2. For **Keyboard shortcut**, type the keys in the box next to it, e.g. `alt+tab`.
3. Tick **Turn on two-hand zoom** if you want to [zoom with both hands](#-two-hand-zoom-opt-in).
4. Click **Save**. A running Spark switches to the new gestures **within a
   second**: no restart needed.

Your choices are saved to `gestures.json` in the Spark folder and loaded
every time Spark starts. **Reset to defaults** puts everything back (and
turns two-hand zoom off).
Only one settings window opens at a time, and Spark keeps tracking your
hand while it is open.

> ℹ️ If you start Spark with `--gestures FILE`, the Settings button edits
> that file instead of `gestures.json`. If a saved file has a mistake, Spark
> keeps your previous gestures and prints why. Two-hand zoom can't be combined
> with `--hand left` or `--hand right`: if you start Spark with one of those,
> the checkbox is ignored.

### Advanced: write the file yourself

`gestures.json` is plain JSON, so you can also edit it by hand
(see [`gestures.example.json`](gestures.example.json)):

```json
{
  "ROCK": "hotkey:alt+tab",
  "PINKY": "hotkey:ctrl+c",
  "FIST": "hotkey:ctrl+v",
  "RIGHT_PINCH": "right_click",
  "TWO_HAND_ZOOM": "on"
}
```

`TWO_HAND_ZOOM` is `"on"` or `"off"` (the settings window's checkbox).

Check it without starting the camera:

```bash
python -m spark --list-gestures
```

Mistakes are all listed at once, and Spark refuses to start until they are
fixed. To use a different file, pass `--gestures FILE`.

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
| `--settings` | Open the gesture settings window |
| `--gestures FILE` | Load bindings from a JSON file (default: `gestures.json`, if present) |
| `--bind GESTURE=ACTION` | Bind one gesture (repeatable; overrides `--gestures`) |
| `--list-gestures` | Show bindings and allowed keys, then exit |
| **Security** | |
| `--start-active` | Start unlocked (default: locked) |
| `--two-hands` | Allow [two-hand zoom](#-two-hand-zoom-opt-in) (a matching left + right pair only) |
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
<summary><b>The Settings button or shortcut doesn't open anything</b></summary>

- Update Spark (see [Updating](#updating)), then run `install.bat` again to
  create the **Spark Settings** shortcut.
- To see the error, run `.venv\Scripts\python.exe -m spark --settings` in the
  Spark folder. If it mentions **tkinter**, reinstall Python from python.org
  and keep **"tcl/tk and IDLE"** ticked.

</details>

<details>
<summary><b>My saved gestures don't take effect</b></summary>

Check the end of your Spark shortcut's **Target** (right-click → Properties).
If it contains `--gestures some-file.json` or `--bind ...`, remove it: those
override the settings window.

</details>

<details>
<summary><b>Two-hand zoom does nothing</b></summary>

- Tick **Turn on two-hand zoom** in Settings and click **Save** (or start
  Spark with `--two-hands`).
- Spark must be unlocked (🟢 **ACTIVE**), and both hands must be fully in
  view: one left and one right hand at a similar distance from the camera.
- Pinch with **both** hands at once; the bar shows `ZOOM` while it works.
- It's ignored if your shortcut uses `--hand left` or `--hand right`.

</details>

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

Folding your finger into a pinch or a fist drags the fingertip down for a
moment before Spark recognises the new pose. Spark corrects for this: a click
goes back to where the cursor was about **0.25 s before** you stopped pointing
(`click_rewind_s` in `spark/config.py`; `0` turns it off).

If clicks still land off target:

- Change pose **quickly and cleanly**, from pointing straight to the fist or pinch.
- Rest your finger on the target for **1 second** first, so the pointer holds.
- Try `--pointer knuckle`: the knuckle barely moves when you fold your finger.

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
| `bindings.py` | Custom gesture bindings, the hotkey allow-list and the two-hand switch |
| `settings_window.py` | The gesture settings window (Tk, loaded only when opened) |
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

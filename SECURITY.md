# Security and privacy

Spark turns a camera image into mouse and keyboard input. That is powerful,
so it is built to be **local, minimal and safe by default**.

## Data handling

| Data | What happens to it |
|---|---|
| Camera frames | Processed in memory, one frame at a time, then discarded. **Never written to disk and never sent over the network.** The preview window shows them only on your screen. |
| Hand landmarks | Kept in memory for the current frame plus a few values for smoothing. Never stored. |
| Network | Used for exactly one thing: the one-time HTTPS download of the hand model from Google's MediaPipe model storage. `--offline` makes any network access impossible. |
| Audit log (optional) | Only with `--audit-log PATH`: JSON lines with a timestamp and the event (`click`, `mouse_down`, `mouse_up`, `scroll`, `volume`, `hotkey`, `lock`, `unlock`, `auto_lock`, `session_start`, `session_end`) plus small fields (button, notches, direction, shortcut key names). **Never** cursor positions, moves, images or screen contents. Created with `0600` permissions (owner only). |
| Telemetry, accounts, analytics | None. |

## Protections

| ID | Protection | How |
|---|---|---|
| S1 | Starts locked | `start_paused=True`. Nothing reaches the OS until an open palm is held for 1 s. |
| S2 | Auto-lock | Locks after `--auto-lock` seconds (default 30) without a usable hand; `0` disables. |
| S3 | One hand only | The tracker looks for 2 hands. If more than one allowed hand is visible, the frame is ignored (treated as "no hand"). `--hand left/right` restricts control to one side. **Opt-in exception:** with `--two-hands`, a single left + right pair of similar size (within 1.5×) may zoom, and only zoom: it never moves the cursor or clicks, does nothing while locked, and is capped at 3 steps per frame. Any other combination of hands is still ignored. |
| S4 | Rate limits | At most 4 clicks per second (left + right combined, sliding window). At most 10 scroll notches and 3 volume steps per frame; the excess is dropped, not queued. |
| S5 | Safe release | The mouse button is released on exit, `Ctrl+C`, lock, crash (`finally`) and hand loss. Losing the hand never clicks. |
| S6 | Emergency stop | PyAutoGUI's corner fail-safe stays on. Spark never moves the cursor to an exact corner itself: it stays 1 px inside the screen edges. |
| S7 | Model integrity | The model's SHA-256 is pinned on first download (`models/hand_landmarker.task.sha256`) and verified on every start, or checked against `--model-sha256`. On mismatch Spark refuses to start and explains how to fix it. |
| S8 | Hardened download | HTTPS only, re-checked after every redirect; 30 s timeout; 50 MB cap (both `Content-Length` and bytes actually read); written to a `.part` file and renamed atomically; partial files deleted on failure. |
| S9 | Offline mode | `--offline` disables socket connections and DNS for the whole process, and never attempts a download. |
| S10 | Camera privacy | No frame is ever written to disk or the network; the camera is released in `finally`; `--no-preview` for screen sharing. |
| S11 | Config validation | Every setting is range-checked at startup. All problems are listed at once, with exit code 2. |
| S12 | Minimal audit log | See *Data handling* above. |
| S13 | Least privilege | Runs as a normal user and needs no administrator rights. On macOS it needs Camera and Accessibility permissions only (see the README); revoke them after use. |
| — | Custom gestures | Only `RIGHT_PINCH`, `SCROLL`, `VOLUME`, `FIST`, `PINKY` and `ROCK` can be rebound; cursor, click/drag and lock gestures are fixed. Shortcuts use an allow-list of key names (no free text, no launching programs), fire once per pose with a cooldown, are capped at 2 per second, never fire while locked, and are audit-logged. Binding files are JSON only, at most 64 KB, and every problem is reported at startup (exit code 2). |
| S14 | Supply chain | Bounded dependency versions; hash-locked install documented (`pip-compile --generate-hashes` + `--require-hashes`); `pip-audit` and `bandit` are part of every check. Each `# nosec` carries a written justification on the same line. |

Every protection has automated tests in `tests/` (mostly `tests/test_security.py`).

## Your responsibilities

- **Lock when you are not using it.** Hold an open palm for 1 s, or press `P`.
  Remember that anyone in front of the camera can control the mouse while
  it is unlocked.
- **Use `--no-preview` when screen sharing** if you don't want others to see
  your camera image.
- **Keep the emergency stop in mind:** move the real mouse into a screen corner.
- **Choose custom shortcuts carefully:** anyone in front of an unlocked camera
  can trigger them. Avoid binding shortcuts that send, delete or pay for things.
- **Protect the audit log** if you enable it. It shows when you clicked and
  scrolled. Don't put it in a shared or synced folder.
- **Keep dependencies updated** and re-run `pip-audit -r requirements.txt`.
- **Don't disable the PyAutoGUI fail-safe**, and don't run Spark as
  administrator or root.
- On macOS, **revoke the Camera and Accessibility permissions** for your
  terminal when you no longer use Spark.

## Known limitations

- Spark cannot tell *who* a hand belongs to. Locking (S1, S2) and the
  one-hand rule (S3) reduce, but do not remove, the risk of someone else
  controlling an unlocked session.
- The model hash is trust-on-first-use unless you pass `--model-sha256` with a
  hash you obtained independently.
- `--offline` blocks Python-level sockets (connections and DNS). MediaPipe runs
  inference locally, but `--offline` is not an OS-level firewall; use one if you
  need a hard guarantee for native code too.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's
private vulnerability reporting instead (the repository's **Security** tab →
**Report a vulnerability**). Include the steps to reproduce, the OS, the
Python version and the output of `python -m spark --version`.

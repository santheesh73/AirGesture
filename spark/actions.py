"""OS input. The only module that touches the mouse, keyboard or screen."""
from __future__ import annotations

import sys
from typing import Protocol, runtime_checkable

#: Windows reports raw wheel units; one notch ("click") of a wheel is 120.
WINDOWS_WHEEL_DELTA = 120

# X11 keysyms for the media volume keys (XF86AudioLowerVolume / RaiseVolume).
# PyAutoGUI has no X11 mapping for 'volumeup'/'volumedown' and would silently
# do nothing, so we register them ourselves.
_XF86_VOLUME_DOWN = 0x1008FF11
_XF86_VOLUME_UP = 0x1008FF13


class EmergencyStop(RuntimeError):
    """The user slammed the cursor into a screen corner (PyAutoGUI fail-safe)."""


class ActuatorUnavailable(RuntimeError):
    """OS input cannot be used here (e.g. no display)."""


@runtime_checkable
class Actuator(Protocol):
    def screen_size(self) -> tuple[int, int]: ...
    def move_to(self, x: int, y: int) -> None: ...
    def mouse_down(self) -> None: ...
    def mouse_up(self) -> None: ...
    def click(self, button: str) -> None: ...
    def scroll(self, notches: int) -> None: ...
    def volume(self, up: bool) -> None: ...
    def hotkey(self, keys: tuple[str, ...]) -> None: ...
    def zoom(self, steps: int) -> None: ...


def _warn(msg: str) -> None:
    print(f"[spark] warning: {msg}", file=sys.stderr)


class PyAutoGUIActuator:
    """Real OS input via PyAutoGUI."""

    def __init__(self) -> None:
        try:
            import pyautogui
        except Exception as exc:  # KeyError('DISPLAY') on headless Linux, etc.
            raise ActuatorUnavailable(f"cannot control the mouse here: {exc!r}") from exc
        self._pg = pyautogui
        # The default 0.1 s pause after every call makes the cursor laggy.
        pyautogui.PAUSE = 0
        # Emergency stop: slamming the cursor into a corner raises FailSafeException.
        pyautogui.FAILSAFE = True
        self._volume_ok = True
        self._volume_warned = False
        if sys.platform.startswith("linux"):
            self._volume_ok = self._map_x11_volume_keys()

    def _map_x11_volume_keys(self) -> bool:
        try:
            from pyautogui import _pyautogui_x11 as x11

            down = x11._display.keysym_to_keycode(_XF86_VOLUME_DOWN)
            up = x11._display.keysym_to_keycode(_XF86_VOLUME_UP)
            if not down or not up:
                return False
            x11.keyboardMapping["volumedown"] = down
            x11.keyboardMapping["volumeup"] = up
            return True
        except Exception:
            return False

    def _call(self, fn, *args, **kwargs) -> None:
        try:
            fn(*args, **kwargs)
        except self._pg.FailSafeException as exc:
            raise EmergencyStop("fail-safe triggered (cursor moved to a screen corner)") from exc

    def screen_size(self) -> tuple[int, int]:
        w, h = self._pg.size()
        return int(w), int(h)

    def move_to(self, x: int, y: int) -> None:
        self._call(self._pg.moveTo, x, y)

    def mouse_down(self) -> None:
        self._call(self._pg.mouseDown)

    def mouse_up(self) -> None:
        # Releasing a button can never do harm, and a button left held down is
        # dangerous, so a release must succeed even while the cursor sits in a
        # fail-safe corner: retry once with the fail-safe check suspended.
        try:
            self._pg.mouseUp()
        except self._pg.FailSafeException:
            self._pg.FAILSAFE = False
            try:
                self._pg.mouseUp()
            finally:
                self._pg.FAILSAFE = True

    def click(self, button: str) -> None:
        self._call(self._pg.click, button=button)

    def scroll(self, notches: int) -> None:
        amount = notches * WINDOWS_WHEEL_DELTA if sys.platform == "win32" else notches
        self._call(self._pg.scroll, amount)

    def volume(self, up: bool) -> None:
        if not self._volume_ok:
            self._warn_volume_once("this desktop does not expose volume keys")
            return
        try:
            self._call(self._pg.press, "volumeup" if up else "volumedown")
        except EmergencyStop:
            raise
        except Exception as exc:
            self._volume_ok = False
            self._warn_volume_once(f"volume keys failed ({exc!r})")

    def hotkey(self, keys: tuple[str, ...]) -> None:
        # Keys were checked against bindings.ALLOWED_KEYS when the config loaded.
        self._call(self._pg.hotkey, *keys)

    def zoom(self, steps: int) -> None:
        """Zoom in (steps > 0) or out, the way apps expect from a keyboard + mouse."""
        if sys.platform == "darwin":
            # macOS apps zoom with Command + / Command -.
            for _ in range(abs(steps)):
                self._call(self._pg.hotkey, "command", "=" if steps > 0 else "-")
            return
        # Windows and Linux: Ctrl + mouse wheel. Always release Ctrl.
        self._pg.keyDown("ctrl")
        try:
            self.scroll(steps)
        finally:
            self._pg.keyUp("ctrl")

    def _warn_volume_once(self, why: str) -> None:
        if not self._volume_warned:
            self._volume_warned = True
            _warn(f"volume control unavailable: {why}; continuing without it")


class DryRunActuator:
    """Records actions instead of performing them. Used by --dry-run and tests."""

    def __init__(self, size: tuple[int, int] = (1920, 1080), echo: bool = False) -> None:
        self.size = size
        self.echo = echo
        self.calls: list[tuple] = []
        self.position: tuple[int, int] | None = None

    def _record(self, *call: object) -> None:
        self.calls.append(call)
        # Moves are far too frequent to print; everything else is useful feedback.
        if self.echo and call[0] != "move_to":
            print("[spark] dry-run:", " ".join(str(c) for c in call))

    def screen_size(self) -> tuple[int, int]:
        return self.size

    def move_to(self, x: int, y: int) -> None:
        self.position = (x, y)
        self._record("move_to", x, y)

    def mouse_down(self) -> None:
        self._record("mouse_down")

    def mouse_up(self) -> None:
        self._record("mouse_up")

    def click(self, button: str) -> None:
        self._record("click", button)

    def scroll(self, notches: int) -> None:
        self._record("scroll", notches)

    def volume(self, up: bool) -> None:
        self._record("volume", "up" if up else "down")

    def hotkey(self, keys: tuple[str, ...]) -> None:
        self._record("hotkey", "+".join(keys))

    def zoom(self, steps: int) -> None:
        self._record("zoom", steps)

    # Test helpers -------------------------------------------------------
    def named(self, *names: str) -> list[tuple]:
        return [c for c in self.calls if c[0] in names]

    def non_moves(self) -> list[tuple]:
        return [c for c in self.calls if c[0] != "move_to"]

"""Security helpers: click rate limiting, the minimal audit log and offline mode."""
from __future__ import annotations

import collections
import json
import os
import socket
import time
from pathlib import Path
from typing import Callable

from spark.actions import Actuator


class RateLimiter:
    """Sliding-window limiter: at most ``max_events`` in any ``window_s`` seconds."""

    def __init__(
        self,
        max_events: int,
        window_s: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_events < 1 or window_s <= 0:
            raise ValueError("max_events must be >= 1 and window_s > 0")
        self.max_events = max_events
        self.window_s = window_s
        self._clock = clock
        self._events: collections.deque[float] = collections.deque()

    def allow(self, cost: int = 1) -> bool:
        """Record and allow ``cost`` events at once, or refuse them all.

        A double click costs 2: it is allowed only if both clicks fit.
        """
        now = self._clock()
        while self._events and now - self._events[0] >= self.window_s:
            self._events.popleft()
        if len(self._events) + cost > self.max_events:
            return False
        self._events.extend([now] * cost)
        return True


class AuditLogActuator:
    """Wraps an actuator and appends one JSON line per meaningful action.

    Logged: clicks, mouse down/up, scroll, volume, hotkeys (key names only),
    lock/unlock/auto-lock, session start/end. Never logged: cursor moves, images, screen contents.
    The file is created with 0600 permissions (owner read/write only).
    """

    def __init__(
        self,
        inner: Actuator,
        path: str | os.PathLike[str],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.inner = inner
        self.path = Path(path)
        self._clock = clock
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        # Refuse to follow a symlink planted at the log path (where supported).
        flags |= getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.path, flags, 0o600)
        try:
            if os.name == "posix":
                # The mode given to os.open only applies to new files; tighten
                # an existing one too. Fails loudly if we do not own the file.
                os.fchmod(fd, 0o600)
            self._fh = os.fdopen(fd, "a", encoding="utf-8")
        except BaseException:
            os.close(fd)
            raise

    # ------------------------------------------------------------- events
    def log_event(self, event: str, **fields: object) -> None:
        if self._fh.closed:
            return
        record = {"ts": round(self._clock(), 3), "event": event, **fields}
        self._fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    # ---------------------------------------------------- Actuator protocol
    def screen_size(self) -> tuple[int, int]:
        return self.inner.screen_size()

    def move_to(self, x: int, y: int) -> None:
        self.inner.move_to(x, y)  # deliberately not logged

    def mouse_down(self) -> None:
        self.inner.mouse_down()
        self.log_event("mouse_down")

    def mouse_up(self) -> None:
        self.inner.mouse_up()
        self.log_event("mouse_up")

    def click(self, button: str) -> None:
        self.inner.click(button)
        self.log_event("click", button=button)

    def scroll(self, notches: int) -> None:
        self.inner.scroll(notches)
        self.log_event("scroll", notches=notches)

    def volume(self, up: bool) -> None:
        self.inner.volume(up)
        self.log_event("volume", direction="up" if up else "down")

    def hotkey(self, keys: tuple[str, ...]) -> None:
        self.inner.hotkey(keys)
        self.log_event("hotkey", keys="+".join(keys))

    def zoom(self, steps: int) -> None:
        self.inner.zoom(steps)
        self.log_event("zoom", steps=steps)


class NetworkDisabledError(OSError):
    """Raised by any network attempt after disable_network()."""


def disable_network() -> Callable[[], None]:
    """Make outbound network access impossible for this process (--offline).

    Patches the socket entry points every Python networking library goes
    through. Returns a function that restores them (used by tests).
    """
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)

    def _blocked(*_args: object, **_kwargs: object):
        raise NetworkDisabledError("network access is disabled (--offline)")

    socket.socket.connect = _blocked  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked  # type: ignore[method-assign]
    socket.create_connection = _blocked  # type: ignore[assignment]
    socket.getaddrinfo = _blocked  # type: ignore[assignment]

    def restore() -> None:
        (
            socket.socket.connect,  # type: ignore[method-assign]
            socket.socket.connect_ex,  # type: ignore[method-assign]
            socket.create_connection,
            socket.getaddrinfo,
        ) = saved

    return restore

"""Shared test helpers. Tests never touch a camera, the network or the real mouse."""
from __future__ import annotations

import pytest


class FakeClock:
    """A controllable replacement for time.monotonic."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def tick(self, dt: float = 1 / 30) -> float:
        self.now += dt
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()

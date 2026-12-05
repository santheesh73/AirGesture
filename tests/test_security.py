"""Tests for security requirements S1-S14. No camera, network or real mouse."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import socket
import stat
import sys

import numpy as np
import pytest

from naniksa import app
from naniksa.actions import DryRunActuator
from naniksa.config import Config
from naniksa.controller import Controller, State
from naniksa.gestures import Gesture
from naniksa.hand_tracker import Hand, ModelError, TrackedFrame, ensure_model, pin_path, select_hand
from naniksa.security import AuditLogActuator, NetworkDisabledError, RateLimiter, disable_network
from tests.conftest import FakeClock, make_hand

G = Gesture
CENTRE = (0.5, 0.375)


# ----------------------------------------------------------------- helpers
class StrictActuator(DryRunActuator):
    """Also records screen_size(), so 'zero actuator calls' really means zero."""

    def screen_size(self):
        self.calls.append(("screen_size",))
        return super().screen_size()


def ctrl(clock, actuator=None, events=None, **overrides):
    cfg = dataclasses.replace(Config(), **overrides)
    act = actuator or DryRunActuator()
    sink = events.append if events is not None else None
    return Controller(cfg, act, clock=clock, event_sink=sink), act


def feed(c, clock, gesture, frames=1, anchor=CENTRE, dy=0.0):
    x, y = anchor
    for _ in range(frames):
        clock.tick()
        y += dy
        c.update(gesture, (x, y) if gesture is not None else None)
    return (x, y)


def quick_click(c, clock):
    feed(c, clock, G.LEFT_PINCH, frames=2)
    feed(c, clock, G.MOVE, frames=1)


# ---------------------------------------------------------- S1 start locked
def test_starts_locked_with_zero_actuator_calls(clock):
    act = StrictActuator()
    c, _ = ctrl(clock, act)  # default config: start_paused=True
    assert c.state is State.LOCKED
    for g in (G.MOVE, G.LEFT_PINCH, G.MOVE, G.RIGHT_PINCH, G.SCROLL, G.VOLUME, G.FIST):
        feed(c, clock, g, frames=20, dy=-0.02)
    assert act.calls == []


def test_open_palm_unlocks(clock):
    events = []
    c, act = ctrl(clock, events=events)
    feed(c, clock, G.OPEN_PALM, frames=20)
    assert c.state is State.LOCKED  # 0.67 s is not enough
    feed(c, clock, G.OPEN_PALM, frames=15)
    assert c.state is State.ACTIVE
    assert events == ["unlock"]
    feed(c, clock, G.MOVE, frames=3)
    assert act.named("move_to")


# ------------------------------------------------------------ S2 auto-lock
def test_auto_lock_after_no_hand(clock):
    events = []
    c, act = ctrl(clock, events=events, start_paused=False, auto_lock_seconds=30)
    feed(c, clock, G.MOVE, frames=3)
    feed(c, clock, None, frames=29 * 30)
    assert c.state is State.ACTIVE
    feed(c, clock, None, frames=40)
    assert c.state is State.LOCKED
    assert events == ["auto_lock"]


def test_auto_lock_disabled_with_zero(clock):
    c, _ = ctrl(clock, start_paused=False, auto_lock_seconds=0)
    feed(c, clock, None, frames=120 * 30)
    assert c.state is State.ACTIVE


def test_auto_lock_mid_drag_releases(clock):
    c, act = ctrl(clock, start_paused=False, auto_lock_seconds=1)
    feed(c, clock, G.LEFT_PINCH, frames=20)
    assert c.state is State.DRAGGING
    feed(c, clock, None, frames=40)
    assert c.state is State.LOCKED
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]


# ----------------------------------------------------------- S4 rate limits
def test_rate_limiter_sliding_window():
    clock = FakeClock()
    rl = RateLimiter(4, 1.0, clock)
    assert [rl.allow() for _ in range(5)] == [True, True, True, True, False]
    clock.tick(0.5)
    assert not rl.allow()
    clock.tick(0.5)  # the first four are now exactly 1 s old: out of the window
    assert rl.allow()
    with pytest.raises(ValueError):
        RateLimiter(0, 1.0)


def test_click_flood_capped(clock):
    c, act = ctrl(clock, start_paused=False)
    click_times = []
    for _ in range(10):  # 10 quick pinches in ~1 s
        before = len(act.named("click"))
        quick_click(c, clock)
        if len(act.named("click")) > before:
            click_times.append(clock.now)
    assert 0 < len(click_times) <= 4
    for t in click_times:  # no 1 s window ever holds more than 4
        assert sum(1 for u in click_times if t <= u < t + 1.0) <= 4
    assert c.clicks_refused == 10 - len(click_times)


def test_left_and_right_clicks_share_the_limit(clock):
    c, act = ctrl(clock, start_paused=False, right_click_cooldown_s=0)
    for _ in range(3):
        quick_click(c, clock)
        feed(c, clock, G.RIGHT_PINCH, frames=1)
        feed(c, clock, G.MOVE, frames=1)
    assert len(act.named("click")) == 4


def test_scroll_spike_capped(clock):
    c, act = ctrl(clock, start_paused=False)
    feed(c, clock, G.SCROLL, frames=1, anchor=(0.5, 0.9))
    feed(c, clock, G.SCROLL, frames=1, anchor=(0.5, 0.05))  # a 28-notch jump in one frame
    assert act.named("scroll") == [("scroll", 10)]
    feed(c, clock, G.SCROLL, frames=5, anchor=(0.5, 0.05))  # the excess is dropped, not queued
    assert act.named("scroll") == [("scroll", 10)]


def test_volume_spike_capped(clock):
    c, act = ctrl(clock, start_paused=False)
    feed(c, clock, G.VOLUME, frames=1, anchor=(0.5, 0.9))
    feed(c, clock, G.VOLUME, frames=1, anchor=(0.5, 0.1))  # 16 steps in one frame
    assert act.named("volume") == [("volume", "up")] * 3


# ------------------------------------------------------------ S3 one hand
def _hand(side: str, **kw) -> Hand:
    return Hand(tuple(make_hand(**kw)), side, 0.9)


def test_two_hands_ignored():
    assert select_hand([_hand("Left"), _hand("Right")], "any") == (None, "multiple")
    assert select_hand([], "any") == (None, "none")
    one = _hand("Right")
    assert select_hand([one], "any") == (one, "ok")


def test_hand_filter():
    left, right = _hand("Left"), _hand("Right")
    assert select_hand([right], "left") == (None, "not_allowed")
    assert select_hand([left, right], "left") == (left, "ok")
    assert select_hand([left, right], "right") == (right, "ok")
    assert select_hand([left, _hand("Left")], "left") == (None, "multiple")


def test_cli_hand_flag_validated():
    args = app.build_parser().parse_args(["--hand", "left"])
    assert app.config_from_args(args).allowed_hand == "left"
    with pytest.raises(SystemExit) as exc:
        app.build_parser().parse_args(["--hand", "both"])
    assert exc.value.code == 2


# ------------------------------------------------- S7/S8/S9 model integrity
MODEL = b"fake hand model bytes" * 100


class FakeResp:
    def __init__(self, data=MODEL, url="https://example.test/model.task", length="auto", chunk=None):
        self._data = data
        self._pos = 0
        self._url = url
        self._chunk = chunk
        self.headers = {} if length is None else {"Content-Length": str(len(data) if length == "auto" else length)}

    def geturl(self):
        return self._url

    def read(self, n=-1):
        n = len(self._data) if n is None or n < 0 else n
        if self._chunk:
            n = min(n, self._chunk)
        out = self._data[self._pos:self._pos + n]
        self._pos += len(out)
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    def __init__(self, resp=None):
        self.resp = resp or FakeResp()
        self.calls = []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        return self.resp


def model_cfg(tmp_path, **kw):
    return dataclasses.replace(Config(), model_path=tmp_path / "models" / "hand_landmarker.task", **kw)


def test_download_atomic_and_hash_pinned(tmp_path):
    cfg = model_cfg(tmp_path)
    opener = FakeOpener()
    path = ensure_model(cfg, opener)
    assert path.read_bytes() == MODEL
    assert opener.calls == [(cfg.model_url, 30.0)]
    assert pin_path(path).read_text().strip() == hashlib.sha256(MODEL).hexdigest()
    assert not list(path.parent.glob("*.part"))
    ensure_model(cfg, FakeOpener())  # second start: verified, not downloaded again


def test_hash_pin_then_tamper_detected(tmp_path):
    cfg = model_cfg(tmp_path)
    path = ensure_model(cfg, FakeOpener())
    path.write_bytes(MODEL + b"evil")
    with pytest.raises(ModelError, match="does not match the pinned"):
        ensure_model(cfg, FakeOpener())


def test_corrupted_pin_refused(tmp_path):
    cfg = model_cfg(tmp_path)
    path = ensure_model(cfg, FakeOpener())
    pin_path(path).write_text("not-a-hash")
    with pytest.raises(ModelError, match="corrupted"):
        ensure_model(cfg)


def test_expected_hash_match_and_mismatch(tmp_path):
    good = hashlib.sha256(MODEL).hexdigest()
    assert ensure_model(model_cfg(tmp_path, model_sha256=good.upper()), FakeOpener()).is_file()
    with pytest.raises(ModelError, match="does not match --model-sha256"):
        ensure_model(model_cfg(tmp_path, model_sha256="0" * 64))


def test_offline_without_model_fails_clearly(tmp_path):
    opener = FakeOpener()
    with pytest.raises(ModelError, match="--offline"):
        ensure_model(model_cfg(tmp_path, offline=True), opener)
    assert opener.calls == []


def test_offline_with_verified_model_works(tmp_path):
    ensure_model(model_cfg(tmp_path), FakeOpener())
    opener = FakeOpener()
    assert ensure_model(model_cfg(tmp_path, offline=True), opener).is_file()
    assert opener.calls == []


def test_non_https_refused(tmp_path):
    opener = FakeOpener()
    with pytest.raises(ModelError, match="non-HTTPS"):
        ensure_model(model_cfg(tmp_path, model_url="http://example.test/m.task"), opener)
    assert opener.calls == []
    assert "model_url must start with https://" in " ".join(
        dataclasses.replace(Config(), model_url="http://x").validate()
    )


def test_redirect_to_http_refused_and_partial_removed(tmp_path):
    cfg = model_cfg(tmp_path)
    with pytest.raises(ModelError, match="non-HTTPS"):
        ensure_model(cfg, FakeOpener(FakeResp(url="http://evil.test/m.task")))
    assert not cfg.model_path.exists()
    assert not list(cfg.model_path.parent.glob("*.part"))


def test_https_only_redirect_handler():
    from naniksa.hand_tracker import _HttpsOnlyRedirect

    with pytest.raises(ModelError):
        _HttpsOnlyRedirect().redirect_request(None, None, 302, "Found", {}, "http://evil.test/")


def test_size_cap_by_content_length(tmp_path):
    cfg = model_cfg(tmp_path, max_model_bytes=100)
    with pytest.raises(ModelError, match="limit"):
        ensure_model(cfg, FakeOpener(FakeResp(length=10_000)))
    assert not cfg.model_path.exists()


def test_size_cap_by_bytes_read_deletes_partial(tmp_path):
    cfg = model_cfg(tmp_path, max_model_bytes=100)
    # The server lies (no Content-Length) and streams too much.
    with pytest.raises(ModelError, match="limit"):
        ensure_model(cfg, FakeOpener(FakeResp(length=None, chunk=64)))
    assert not cfg.model_path.exists()
    assert not list(cfg.model_path.parent.glob("*.part"))


def test_network_error_becomes_model_error(tmp_path):
    def broken(url, timeout):
        raise OSError("connection reset")

    with pytest.raises(ModelError, match="download failed"):
        ensure_model(model_cfg(tmp_path), broken)


def test_disable_network_blocks_sockets():
    restore = disable_network()
    try:
        with pytest.raises(NetworkDisabledError):
            socket.create_connection(("example.com", 443), timeout=1)
        with pytest.raises(NetworkDisabledError):
            socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        try:
            with pytest.raises(NetworkDisabledError):
                s.connect(("127.0.0.1", 9))
        finally:
            s.close()
    finally:
        restore()
    assert socket.create_connection is not None and "_blocked" not in repr(socket.getaddrinfo)


# ------------------------------------------------------ S11 validation
def test_config_validation_rejects_bad_values():
    bad = dataclasses.replace(
        Config(),
        min_detection_confidence=0.0, pinch_on=0.5, pinch_off=0.4, stable_frames=0,
        max_clicks_per_second=25, allowed_hand="both", model_sha256="abc",
        box_x_min=0.9, box_x_max=0.2, auto_lock_seconds=-1, beta=float("nan"),
    )
    errors = bad.validate()
    joined = "\n".join(errors)
    for field in ("min_detection_confidence", "pinch_on must be smaller", "stable_frames",
                  "max_clicks_per_second", "allowed_hand", "model_sha256", "box_x_min must be smaller",
                  "auto_lock_seconds", "beta"):
        assert field in joined
    assert len(errors) >= 9  # all errors at once, not just the first
    assert Config().validate() == []


def test_bad_cli_values_exit_2(capsys):
    assert app.main(["--min-cutoff", "-1", "--auto-lock", "-5", "--model-sha256", "zz"]) == 2
    err = capsys.readouterr().err
    assert err.count("[naniksa] config error:") == 3


# ------------------------------------------------------------- S12 audit
def test_audit_log_events_no_moves_and_0600(tmp_path):
    clock = FakeClock()
    path = tmp_path / "audit.jsonl"
    audit = AuditLogActuator(DryRunActuator(), path)
    c, _ = ctrl(clock, audit, events=None, start_paused=False)
    feed(c, clock, G.MOVE, frames=10, dy=0.01)
    quick_click(c, clock)
    feed(c, clock, G.LEFT_PINCH, frames=20)
    feed(c, clock, G.MOVE, frames=1)
    feed(c, clock, G.SCROLL, frames=1, anchor=(0.5, 0.5))
    feed(c, clock, G.SCROLL, frames=1, anchor=(0.5, 0.4))
    feed(c, clock, G.VOLUME, frames=1, anchor=(0.5, 0.5))
    feed(c, clock, G.VOLUME, frames=1, anchor=(0.5, 0.44))
    audit.close()

    records = [json.loads(line) for line in path.read_text().splitlines()]
    events = [r["event"] for r in records]
    assert events == ["click", "mouse_down", "mouse_up", "scroll", "volume"]
    assert records[0]["button"] == "left" and records[3]["notches"] == 3
    assert records[4]["direction"] == "up"
    assert all(set(r) <= {"ts", "event", "button", "notches", "direction"} for r in records)
    assert "move" not in path.read_text()
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_audit_log_tightens_existing_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text("")
    path.chmod(0o644)
    AuditLogActuator(DryRunActuator(), path).close()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_lock_events_reach_audit_log(tmp_path):
    clock = FakeClock()
    path = tmp_path / "audit.jsonl"
    audit = AuditLogActuator(DryRunActuator(), path)
    c, _ = ctrl(clock, audit, auto_lock_seconds=1)
    c._event_sink = audit.log_event
    feed(c, clock, G.OPEN_PALM, frames=35)  # unlock
    feed(c, clock, G.FIST, frames=2)
    feed(c, clock, G.OPEN_PALM, frames=35)  # lock
    feed(c, clock, G.FIST, frames=2)
    feed(c, clock, G.OPEN_PALM, frames=35)  # unlock
    feed(c, clock, None, frames=40)  # walk away: auto-lock
    audit.close()
    events = [json.loads(x)["event"] for x in path.read_text().splitlines()]
    assert events == ["unlock", "lock", "unlock", "auto_lock"]


# ------------------------------------------------- full app loop (no camera)
class FakeTracker:
    """Plays back synthetic frames, then simulates Ctrl+C (or a crash)."""

    connections: list = []

    def __init__(self, frames, end=KeyboardInterrupt, clock=None):
        self._frames = iter(frames)
        self._end = end
        self.clock = clock or FakeClock()
        self.closed = False

    def read(self):
        self.clock.tick()  # one camera frame = 1/30 s
        try:
            hands = next(self._frames)
        except StopIteration:
            raise self._end() from None
        return TrackedFrame(np.zeros((480, 480, 3), np.uint8), hands)

    def close(self):
        self.closed = True


def _run(frames, tmp_path, end=KeyboardInterrupt, **overrides):
    cfg = dataclasses.replace(Config(), show_preview=False, **overrides)
    tracker = FakeTracker(frames, end)
    act = DryRunActuator()
    code = app.run(cfg, tracker_factory=lambda c, m: tracker, actuator=act,
                   model_resolver=lambda c: tmp_path / "unused.task", clock=tracker.clock)
    return code, act, tracker


def test_app_two_hands_never_act(tmp_path):
    two = [_hand("Left", index=True, middle=False, ring=False, pinky=False),
           _hand("Right", index=True, middle=False, ring=False, pinky=False)]
    code, act, tracker = _run([two] * 60, tmp_path, start_paused=False)
    assert code == 0 and act.calls == [] and tracker.closed


def test_app_crash_mid_drag_releases_button(tmp_path):
    pinch = [_hand("Right", index=True, middle=False, ring=False, pinky=False, pinch="index")]
    cfg = dataclasses.replace(Config(), show_preview=False, start_paused=False)
    tracker = FakeTracker([pinch] * 40, RuntimeError)
    act = DryRunActuator()
    with pytest.raises(RuntimeError):
        app.run(cfg, tracker_factory=lambda c, m: tracker, actuator=act,
                model_resolver=lambda c: tmp_path / "unused.task", clock=tracker.clock)
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]
    assert tracker.closed


def test_app_model_error_exits_2(tmp_path, capsys):
    def bad(cfg):
        raise ModelError("tampered")

    cfg = dataclasses.replace(Config(), show_preview=False)
    assert app.run(cfg, model_resolver=bad, actuator=DryRunActuator()) == 2
    assert "[naniksa] model error: tampered" in capsys.readouterr().err


def test_app_offline_blocks_network(tmp_path, monkeypatch):
    restores = []

    def spy():
        restores.append(disable_network())

    monkeypatch.setattr(app, "disable_network", spy)
    try:
        code, _, _ = _run([], tmp_path, offline=True)
        assert code == 0 and len(restores) == 1
        with pytest.raises(NetworkDisabledError):
            socket.create_connection(("example.com", 443))
    finally:
        for r in restores:
            r()


def test_app_audit_session_events(tmp_path):
    path = tmp_path / "audit.jsonl"
    code, _, _ = _run([[]] * 3, tmp_path, audit_log_path=path)
    events = [json.loads(x)["event"] for x in path.read_text().splitlines()]
    assert code == 0 and events == ["session_start", "session_end"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")
def test_no_frames_written_to_disk(tmp_path, monkeypatch):
    """S10: a whole session writes nothing except what we asked for (the audit log)."""
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.rglob("*"))
    frames = [[_hand("Right", index=True, middle=False, ring=False, pinky=False)]] * 30
    _run(frames, tmp_path, start_paused=False)
    assert set(tmp_path.rglob("*")) == before


def test_app_end_to_end_unlock_move_click(tmp_path):
    """Synthetic camera frames drive the real loop: unlock, move, click."""
    palm = [_hand("Right", thumb=True)]
    point = [_hand("Right", index=True, middle=False, ring=False, pinky=False)]
    pinch = [_hand("Right", index=True, middle=False, ring=False, pinky=False, pinch="index")]
    frames = [palm] * 40 + [point] * 10 + [pinch] * 6 + [point] * 6
    code, act, _ = _run(frames, tmp_path)  # default: starts locked
    assert code == 0
    assert act.named("move_to")
    assert act.non_moves() == [("click", "left")]

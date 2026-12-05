"""Custom gesture bindings: parsing, files, CLI, controller behaviour and limits."""
from __future__ import annotations

import dataclasses
import json

import pytest

from naniksa import app
from naniksa.actions import DryRunActuator
from naniksa.bindings import (
    DEFAULT_BINDINGS,
    MAX_FILE_BYTES,
    REMAPPABLE,
    Action,
    BindingError,
    binding_errors,
    load_file,
    merge,
    parse_action,
    parse_bind_args,
)
from naniksa.config import Config
from naniksa.controller import Controller, State
from naniksa.gestures import Gesture, classify
from naniksa.security import AuditLogActuator
from tests.conftest import FakeClock, make_hand

G = Gesture
CFG = Config()
CENTRE = (0.5, 0.375)


def ctrl(clock, bindings=None, actuator=None, **overrides):
    cfg = dataclasses.replace(
        Config(), start_paused=False, bindings=merge(bindings or {}), **overrides
    )
    act = actuator or DryRunActuator()
    return Controller(cfg, act, clock=clock), act


def feed(c, clock, gesture, frames=1, anchor=CENTRE, dy=0.0):
    x, y = anchor
    for _ in range(frames):
        clock.tick()
        y += dy
        c.update(gesture, (x, y))
    return (x, y)


# ------------------------------------------------------------- new poses
@pytest.mark.parametrize("scale", [1.0, 0.5])
def test_pinky_and_rock_poses(scale):
    pinky = make_hand(index=False, middle=False, ring=False, pinky=True, scale=scale)
    rock = make_hand(index=True, middle=False, ring=False, pinky=True, scale=scale)
    assert classify(pinky, CFG) is G.PINKY
    assert classify(rock, CFG) is G.ROCK


def test_remappable_names_match_gesture_enum():
    for name in REMAPPABLE:
        assert G[name].name == name
    assert set(DEFAULT_BINDINGS) == set(REMAPPABLE)


# --------------------------------------------------------------- parsing
def test_parse_valid_actions():
    assert parse_action("scroll") == Action("scroll")
    assert parse_action(" Double_Click ") == Action("double_click")
    assert parse_action("hotkey:ctrl+shift+s") == Action("hotkey", ("ctrl", "shift", "s"))
    assert parse_action("hotkey:F5") == Action("hotkey", ("f5",))
    assert str(parse_action("hotkey:alt+tab")) == "hotkey:alt+tab"


@pytest.mark.parametrize("bad", [
    "explode",                   # unknown action
    "hotkey:",                   # no keys
    "hotkey:ctrl++c",            # empty key
    "hotkey:ctrl+shift",         # modifiers only
    "hotkey:ctrl+c+c",           # repeated key
    "hotkey:ctrl+alt+shift+a+b",  # too many keys
    "hotkey:ctrl+é",             # not allow-listed
    "hotkey:hello world",        # not a key name
    "run:calc.exe",              # launching programs is not an action
])
def test_parse_rejects_bad_actions(bad):
    with pytest.raises(BindingError):
        parse_action(bad)


def test_fixed_gestures_cannot_be_remapped():
    errors = binding_errors({"MOVE": "scroll", "LEFT_PINCH": "none", "OPEN_PALM": "none"})
    assert len(errors) == 3 and all("cannot be remapped" in e for e in errors)


def test_merge_lists_every_error_and_is_case_insensitive():
    with pytest.raises(BindingError) as exc:
        merge({"rock": "explode", "FOO": "scroll", "open_palm": "none"})
    assert len(exc.value.errors) == 3
    merged = merge({"rock": "HOTKEY:Ctrl+C"})
    assert merged["ROCK"] == "hotkey:ctrl+c"
    assert merged["SCROLL"] == "scroll"  # untouched defaults kept


def test_parse_bind_args():
    assert parse_bind_args(["rock=hotkey:alt+tab"]) == {"ROCK": "hotkey:alt+tab"}
    with pytest.raises(BindingError):
        parse_bind_args(["rock", "=scroll"])


# ----------------------------------------------------------------- files
def test_load_file(tmp_path):
    path = tmp_path / "gestures.json"
    path.write_text(json.dumps({"ROCK": "hotkey:ctrl+c", "PINKY": "double_click"}))
    assert merge(load_file(path))["ROCK"] == "hotkey:ctrl+c"


@pytest.mark.parametrize("content", ["{not json", '["ROCK"]', '{"ROCK": 5}'])
def test_load_file_rejects_bad_content(tmp_path, content):
    path = tmp_path / "gestures.json"
    path.write_text(content)
    with pytest.raises(BindingError):
        load_file(path)


def test_load_file_size_cap_and_missing(tmp_path):
    big = tmp_path / "big.json"
    big.write_text("{" + " " * MAX_FILE_BYTES + "}")
    with pytest.raises(BindingError, match="limit"):
        load_file(big)
    with pytest.raises(BindingError, match="cannot read"):
        load_file(tmp_path / "missing.json")


def test_config_validate_checks_bindings():
    bad = dataclasses.replace(Config(), bindings={"ROCK": "hotkey:ctrl+é", "MOVE": "none"})
    errors = bad.validate()
    assert sum(e.startswith("binding:") for e in errors) == 2


# ------------------------------------------------------------------- CLI
def test_cli_file_then_bind_override(tmp_path):
    path = tmp_path / "g.json"
    path.write_text(json.dumps({"ROCK": "hotkey:ctrl+c", "PINKY": "double_click"}))
    args = app.build_parser().parse_args(["--gestures", str(path), "--bind", "ROCK=hotkey:alt+tab"])
    cfg = app.config_from_args(args)
    assert cfg.bindings["ROCK"] == "hotkey:alt+tab"
    assert cfg.bindings["PINKY"] == "double_click"
    assert cfg.validate() == []


def test_cli_bad_binding_exits_2(capsys):
    assert app.main(["--bind", "OPEN_PALM=none", "--bind", "ROCK=explode"]) == 2
    assert capsys.readouterr().err.count("[naniksa] gesture binding error:") == 2


def test_cli_list_gestures(capsys):
    assert app.main(["--bind", "ROCK=hotkey:ctrl+c", "--list-gestures"]) == 0
    out = capsys.readouterr().out
    assert "ROCK" in out and "hotkey:ctrl+c" in out and "(default: none)" in out


# ------------------------------------------------------------ controller
def test_default_bindings_keep_v1_behaviour(clock):
    c, act = ctrl(clock)
    feed(c, clock, G.FIST, frames=10)
    feed(c, clock, G.PINKY, frames=10)
    feed(c, clock, G.ROCK, frames=10)
    assert act.calls == []
    feed(c, clock, G.RIGHT_PINCH, frames=3)
    assert act.non_moves() == [("click", "right")]


def test_hotkey_fires_once_per_hold(clock):
    c, act = ctrl(clock, {"ROCK": "hotkey:ctrl+c"})
    feed(c, clock, G.ROCK, frames=60)  # held 2 s: one shortcut, not sixty
    assert act.non_moves() == [("hotkey", "ctrl+c")]
    feed(c, clock, G.FIST, frames=2)
    feed(c, clock, G.ROCK, frames=2)
    assert act.non_moves() == [("hotkey", "ctrl+c")] * 2


def test_hotkey_cooldown(clock):
    c, act = ctrl(clock, {"ROCK": "hotkey:ctrl+c"})
    feed(c, clock, G.ROCK, frames=2)
    feed(c, clock, G.FIST, frames=2)
    feed(c, clock, G.ROCK, frames=2)  # ~0.13 s later: inside the 0.6 s cooldown
    assert len(act.named("hotkey")) == 1


def test_hotkey_rate_limited_across_gestures(clock):
    c, act = ctrl(clock, {"ROCK": "hotkey:ctrl+c", "PINKY": "hotkey:ctrl+v",
                          "FIST": "hotkey:ctrl+z"}, action_cooldown_s=0)
    for g in (G.ROCK, G.PINKY, G.FIST, G.ROCK, G.PINKY):
        feed(c, clock, g, frames=1)
    assert len(act.named("hotkey")) == 2  # max_hotkeys_per_second
    assert c.hotkeys_refused == 3


def test_locked_blocks_hotkeys(clock):
    c, act = ctrl(clock, {"ROCK": "hotkey:ctrl+c"})
    c.lock()
    feed(c, clock, G.ROCK, frames=30)
    assert act.calls == []


def test_double_click_counts_as_two_clicks(clock):
    c, act = ctrl(clock, {"PINKY": "double_click"}, action_cooldown_s=0)
    feed(c, clock, G.PINKY, frames=1)
    assert act.non_moves() == [("click", "left"), ("click", "left")]
    feed(c, clock, G.FIST, frames=1)
    feed(c, clock, G.PINKY, frames=1)  # clicks 3 and 4
    feed(c, clock, G.FIST, frames=1)
    feed(c, clock, G.PINKY, frames=1)  # would be 5 and 6 in 1 s: refused whole
    assert len(act.named("click")) == 4
    assert c.clicks_refused == 2


def test_swap_scroll_and_volume(clock):
    c, act = ctrl(clock, {"SCROLL": "volume", "VOLUME": "scroll"})
    end = feed(c, clock, G.SCROLL, frames=4, anchor=(0.5, 0.5), dy=-0.03)
    assert act.named("volume") and not act.named("scroll")
    feed(c, clock, G.VOLUME, frames=4, anchor=end, dy=-0.03)
    assert act.named("scroll")


def test_remapped_gesture_drops_old_action(clock):
    c, act = ctrl(clock, {"RIGHT_PINCH": "hotkey:esc", "FIST": "left_click"})
    feed(c, clock, G.RIGHT_PINCH, frames=3)
    feed(c, clock, G.FIST, frames=3)
    assert act.non_moves() == [("hotkey", "esc"), ("click", "left")]


def test_left_pinch_and_palm_unaffected_by_bindings(clock):
    c, act = ctrl(clock, {"FIST": "hotkey:ctrl+c"})
    feed(c, clock, G.LEFT_PINCH, frames=2)
    feed(c, clock, G.MOVE, frames=1)
    assert act.non_moves() == [("click", "left")]
    feed(c, clock, G.OPEN_PALM, frames=35)
    assert c.state is State.LOCKED


def test_audit_log_records_hotkeys(tmp_path):
    clock = FakeClock()
    path = tmp_path / "audit.jsonl"
    audit = AuditLogActuator(DryRunActuator(), path)
    c, _ = ctrl(clock, {"ROCK": "hotkey:alt+tab"}, actuator=audit)
    feed(c, clock, G.ROCK, frames=3)
    audit.close()
    records = [json.loads(x) for x in path.read_text().splitlines()]
    assert [(r["event"], r["keys"]) for r in records] == [("hotkey", "alt+tab")]

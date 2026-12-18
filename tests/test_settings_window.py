from __future__ import annotations

import json

from spark import bindings as rules
from spark.app import build_parser, config_from_args
from spark.settings_window import bindings_to_form, form_to_bindings, load_saved, save


def test_form_round_trips_the_defaults():
    bindings, errors = form_to_bindings(bindings_to_form(rules.DEFAULT_BINDINGS))
    assert errors == [] and bindings == dict(rules.DEFAULT_BINDINGS)


def test_shortcut_keys_are_normalised_and_checked():
    form = bindings_to_form(rules.DEFAULT_BINDINGS)
    form["ROCK"] = ("hotkey", " Ctrl + Shift + T ")
    bindings, errors = form_to_bindings(form)
    assert errors == [] and bindings["ROCK"] == "hotkey:ctrl+shift+t"

    form["PINKY"] = ("hotkey", "ctrl+notakey")
    _, errors = form_to_bindings(form)
    assert errors and any("notakey" in e for e in errors)


def test_save_then_load(tmp_path):
    path = tmp_path / "gestures.json"
    save(path, {**rules.DEFAULT_BINDINGS, "FIST": "hotkey:ctrl+v"})
    assert json.loads(path.read_text())["FIST"] == "hotkey:ctrl+v"
    assert load_saved(path)["FIST"] == "hotkey:ctrl+v"
    assert not (tmp_path / "gestures.json.part").exists()


def test_missing_or_broken_file_falls_back_to_defaults(tmp_path):
    assert load_saved(tmp_path / "nope.json") == dict(rules.DEFAULT_BINDINGS)
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert load_saved(bad) == dict(rules.DEFAULT_BINDINGS)


def test_spark_loads_the_saved_settings_at_start(tmp_path):
    path = tmp_path / "gestures.json"
    save(path, {"ROCK": "hotkey:alt+tab"})
    cfg = config_from_args(build_parser().parse_args([]), saved_gestures=path)
    assert cfg.bindings["ROCK"] == "hotkey:alt+tab"
    # An explicit --gestures file wins over the saved settings.
    other = tmp_path / "other.json"
    save(other, {"ROCK": "double_click"})
    cfg = config_from_args(build_parser().parse_args(["--gestures", str(other)]), saved_gestures=path)
    assert cfg.bindings["ROCK"] == "double_click"


# ------------------------------------------------ button and live reload
def test_settings_button_sits_inside_the_mini_bar():
    import numpy as np

    from spark.app import _MINI_BAR_H, OverlayInfo, add_compact_bar, settings_button_rect

    x0, y0, x1, y1 = settings_button_rect(400)
    assert 0 < x0 < x1 <= 400 and 0 <= y0 < y1 <= _MINI_BAR_H
    out = add_compact_bar(np.zeros((300, 400, 3), np.uint8), OverlayInfo(30.0, [], None, "ok"))
    assert out[y0 + 2, x0 + 2].any()  # the button is drawn


def test_saved_settings_are_picked_up_while_running(tmp_path):
    from spark.actions import DryRunActuator
    from spark.app import _BindingsWatcher
    from spark.config import Config
    from spark.controller import Controller
    from spark.gestures import Gesture

    path = tmp_path / "gestures.json"
    save(path, {"ROCK": "none"})
    ctrl = Controller(Config(), DryRunActuator())
    watcher = _BindingsWatcher(path, 1.0)
    watcher.poll(0.0, ctrl)
    assert ctrl.actions[Gesture.ROCK].kind == "none"

    save(path, {"ROCK": "hotkey:alt+tab"})
    import os
    os.utime(path, (1, 1))  # make sure the modification time changes
    watcher.poll(0.5, ctrl)  # too soon: not checked yet
    assert ctrl.actions[Gesture.ROCK].kind == "none"
    watcher.poll(1.5, ctrl)
    assert str(ctrl.actions[Gesture.ROCK]) == "hotkey:alt+tab"


def test_a_broken_save_keeps_the_old_bindings(tmp_path):
    from spark.actions import DryRunActuator
    from spark.app import _BindingsWatcher
    from spark.config import Config
    from spark.controller import Controller
    from spark.gestures import Gesture

    path = tmp_path / "gestures.json"
    save(path, {"ROCK": "double_click"})
    ctrl = Controller(Config(), DryRunActuator())
    watcher = _BindingsWatcher(path, 0.1)
    path.write_text('{"ROCK": "hotkey:ctrl+notakey"}')
    import os
    os.utime(path, (2, 2))
    watcher.poll(1.0, ctrl)
    assert ctrl.actions[Gesture.ROCK].kind != "hotkey"


def test_settings_window_is_not_opened_twice():
    from spark.app import open_settings

    class Running:
        def poll(self):
            return None  # still open

    proc = Running()
    assert open_settings(None, proc) is proc


def test_two_hand_switch_round_trips_and_stays_out_of_the_bindings(tmp_path):
    from spark.settings_window import load_two_hands
    path = tmp_path / "gestures.json"
    save(path, rules.DEFAULT_BINDINGS, two_hands=True)
    assert json.loads(path.read_text())["TWO_HAND_ZOOM"] == "on"
    assert load_two_hands(path) is True
    assert "TWO_HAND_ZOOM" not in rules.load_file(path)
    assert load_saved(path) == dict(rules.DEFAULT_BINDINGS)
    save(path, rules.DEFAULT_BINDINGS, two_hands=False)
    assert load_two_hands(path) is False
    assert load_two_hands(tmp_path / "missing.json") is False


def test_saved_two_hand_switch_turns_zoom_on_at_start(tmp_path):
    path = tmp_path / "gestures.json"
    save(path, rules.DEFAULT_BINDINGS, two_hands=True)
    on = config_from_args(build_parser().parse_args([]), saved_gestures=path)
    assert on.two_hands is True and on.validate() == []
    # A one-hand restriction wins: the switch is ignored rather than failing.
    left = config_from_args(build_parser().parse_args(["--hand", "left"]), saved_gestures=path)
    assert left.two_hands is False and left.validate() == []
    save(path, rules.DEFAULT_BINDINGS, two_hands=False)
    assert config_from_args(build_parser().parse_args([]), saved_gestures=path).two_hands is False


def test_bad_two_hand_value_is_reported(tmp_path):
    import pytest
    path = tmp_path / "gestures.json"
    path.write_text('{"TWO_HAND_ZOOM": "maybe"}')
    with pytest.raises(rules.BindingError) as exc:
        rules.load_options(path)
    assert "TWO_HAND_ZOOM" in exc.value.errors[0]


def test_running_spark_picks_up_the_two_hand_switch(tmp_path):
    import os
    from spark.app import _BindingsWatcher
    from spark.actions import DryRunActuator
    from spark.config import Config
    from spark.controller import Controller
    path = tmp_path / "gestures.json"
    save(path, rules.DEFAULT_BINDINGS, two_hands=False)
    watcher = _BindingsWatcher(path, 0.0)
    controller = Controller(Config(), DryRunActuator())
    save(path, rules.DEFAULT_BINDINGS, two_hands=True)
    os.utime(path, (1, 1))
    watcher.poll(10.0, controller)
    assert watcher.two_hands is True

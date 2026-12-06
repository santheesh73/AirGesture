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

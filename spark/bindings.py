"""Custom gesture bindings: which action each remappable pose triggers. Pure, no OS I/O.

A binding maps a gesture name to an action string:

    scroll | volume                    continuous, driven by vertical hand movement
    left_click | right_click | double_click | none
    hotkey:KEY+KEY...                  keyboard shortcut from an allow-list, e.g. hotkey:ctrl+c

MOVE, LEFT_PINCH and OPEN_PALM are deliberately *not* remappable: they drive
the cursor, click/drag and the lock, so no binding can weaken S1 or S5.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Mapping

#: Gestures whose action can be changed.
REMAPPABLE = ("RIGHT_PINCH", "SCROLL", "VOLUME", "FIST", "PINKY", "ROCK")

#: Gestures with a fixed role (listed so error messages can explain why).
FIXED = {
    "MOVE": "moves the cursor",
    "LEFT_PINCH": "clicks and drags",
    "OPEN_PALM": "locks and unlocks",
    "ZOOM": "zooms with two hands (--two-hands)",
}

DEFAULT_BINDINGS: Mapping[str, str] = {
    "RIGHT_PINCH": "right_click",
    "SCROLL": "scroll",
    "VOLUME": "volume",
    "FIST": "none",  # rest pose: lets you reposition your hand
    "PINKY": "none",
    "ROCK": "none",
}

CONTINUOUS = ("scroll", "volume")
DISCRETE = ("left_click", "right_click", "double_click", "none")

MODIFIER_KEYS = frozenset({"ctrl", "shift", "alt", "win", "command", "option"})
# Keys a hotkey may use. No raw typing of arbitrary text and nothing the OS
# treats as a security key sequence; every name is one PyAutoGUI knows.
ALLOWED_KEYS = MODIFIER_KEYS | frozenset(
    [chr(c) for c in range(ord("a"), ord("z") + 1)]
    + [str(d) for d in range(10)]
    + [f"f{i}" for i in range(1, 13)]
    + [
        "tab", "enter", "esc", "space", "backspace", "delete", "insert",
        "left", "right", "up", "down", "home", "end", "pageup", "pagedown",
        "printscreen", "playpause", "nexttrack", "prevtrack", "volumemute",
    ]
)
MAX_HOTKEY_KEYS = 4
#: A bindings file is a handful of lines; refuse anything suspiciously large.
MAX_FILE_BYTES = 64 * 1024


@dataclass(frozen=True)
class Action:
    kind: str  # one of CONTINUOUS, DISCRETE, or "hotkey"
    keys: tuple[str, ...] = ()

    @property
    def continuous(self) -> bool:
        return self.kind in CONTINUOUS

    def __str__(self) -> str:
        return f"hotkey:{'+'.join(self.keys)}" if self.kind == "hotkey" else self.kind


class BindingError(ValueError):
    """A binding or bindings file is invalid. ``errors`` lists every problem."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


def parse_action(text: str) -> Action:
    """Parse one action string, raising BindingError with a clear message."""
    if not isinstance(text, str):
        raise BindingError([f"action must be a string (got {text!r})"])
    s = text.strip().lower()
    if s in CONTINUOUS or s in DISCRETE:
        return Action(s)
    if s.startswith("hotkey:"):
        keys = tuple(k.strip() for k in s[len("hotkey:"):].split("+"))
        if not keys or any(not k for k in keys):
            raise BindingError([f"{text!r}: empty key in hotkey"])
        bad = [k for k in keys if k not in ALLOWED_KEYS]
        if bad:
            raise BindingError([f"{text!r}: key(s) not allowed: {', '.join(bad)}"])
        if len(keys) > MAX_HOTKEY_KEYS:
            raise BindingError([f"{text!r}: at most {MAX_HOTKEY_KEYS} keys per hotkey"])
        if len(set(keys)) != len(keys):
            raise BindingError([f"{text!r}: repeated key"])
        if all(k in MODIFIER_KEYS for k in keys):
            raise BindingError([f"{text!r}: a hotkey needs at least one non-modifier key"])
        return Action("hotkey", keys)
    choices = ", ".join(CONTINUOUS + DISCRETE)
    raise BindingError([f"unknown action {text!r} (use {choices} or hotkey:KEY+KEY)"])


def binding_errors(bindings: Mapping[str, str]) -> list[str]:
    """Every problem in a gesture -> action mapping (empty = valid)."""
    if not isinstance(bindings, Mapping):
        return ["bindings must be a mapping of gesture name to action"]
    errors: list[str] = []
    for name, action in bindings.items():
        if name in FIXED:
            errors.append(f"{name} cannot be remapped (it {FIXED[name]})")
            continue
        if name not in REMAPPABLE:
            errors.append(f"unknown gesture {name!r} (remappable: {', '.join(REMAPPABLE)})")
            continue
        try:
            parse_action(action)
        except BindingError as exc:
            errors.extend(f"{name}: {e}" for e in exc.errors)
    return errors


def merge(overrides: Mapping[str, str], base: Mapping[str, str] = DEFAULT_BINDINGS) -> dict[str, str]:
    """Defaults plus overrides; gesture names are case-insensitive. Raises BindingError."""
    normalised = {str(k).strip().upper(): v for k, v in overrides.items()}
    errors = binding_errors(normalised)
    if errors:
        raise BindingError(errors)
    merged = dict(base)
    merged.update({k: str(parse_action(v)) for k, v in normalised.items()})
    return merged


def parse_bind_args(items: list[str]) -> dict[str, str]:
    """Parse repeated ``--bind GESTURE=ACTION`` values."""
    out: dict[str, str] = {}
    errors = []
    for item in items:
        name, sep, action = item.partition("=")
        if not sep or not name.strip() or not action.strip():
            errors.append(f"--bind {item!r}: expected GESTURE=ACTION, e.g. ROCK=hotkey:ctrl+c")
            continue
        out[name.strip().upper()] = action.strip()
    if errors:
        raise BindingError(errors)
    return out


#: Non-gesture switches the settings window stores in the same file, with
#: their allowed values. They are kept apart from the gesture bindings.
OPTIONS = {"TWO_HAND_ZOOM": ("on", "off")}


def load_file(path: str | os.PathLike[str]) -> dict[str, str]:
    """Gesture bindings from a JSON file (option keys left out). Raises BindingError."""
    return {k: v for k, v in _read_json(path).items() if k.strip().upper() not in OPTIONS}


def load_options(path: str | os.PathLike[str]) -> dict[str, str]:
    """Option switches (e.g. ``TWO_HAND_ZOOM``) from a JSON file. Raises BindingError."""
    found = {k.strip().upper(): v.strip().lower() for k, v in _read_json(path).items()
             if k.strip().upper() in OPTIONS}
    errors = [f"{k} must be one of {', '.join(OPTIONS[k])} (got {v!r})"
              for k, v in found.items() if v not in OPTIONS[k]]
    if errors:
        raise BindingError(errors)
    return found


def _read_json(path: str | os.PathLike[str]) -> dict[str, str]:
    """Read a JSON bindings file: ``{"ROCK": "hotkey:ctrl+c", ...}``. Raises BindingError."""
    try:
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            raise BindingError([f"{path}: file is {size} bytes, over the {MAX_FILE_BYTES}-byte limit"])
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except BindingError:
        raise
    except (OSError, UnicodeDecodeError) as exc:
        raise BindingError([f"cannot read {path}: {exc}"]) from exc
    except json.JSONDecodeError as exc:
        raise BindingError([f"{path} is not valid JSON: {exc}"]) from exc
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise BindingError([f'{path}: expected an object like {{"ROCK": "hotkey:ctrl+c"}}'])
    return {str(k): v for k, v in data.items()}

"""Settings window for customising gestures (python -m spark --settings).

A small Tk window: one row per remappable gesture, a drop-down for its action
and a box for the keys of a keyboard shortcut. Saving writes the same JSON file
Spark reads at start-up (``gestures.json`` in the project folder), after
checking it with the same rules as ``--gestures``. A checkbox also switches
two-hand zoom on or off (stored as ``"TWO_HAND_ZOOM": "on"/"off"``).

Tk is imported lazily so the rest of Spark, and the tests, never need it.
The form logic (``form_to_bindings`` / ``bindings_to_form``) is pure.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

from spark import bindings as rules

#: Plain-language names for the drop-down, in display order.
ACTION_LABELS = {
    "none": "Do nothing",
    "left_click": "Left click",
    "right_click": "Right click",
    "double_click": "Double click",
    "scroll": "Scroll (move hand up/down)",
    "volume": "Volume (move hand up/down)",
    "hotkey": "Keyboard shortcut",
}

#: How each remappable pose is made, shown next to its name.
POSE_HINTS = {
    "RIGHT_PINCH": "Thumb touches middle fingertip",
    "SCROLL": "Index + middle fingers up",
    "VOLUME": "Index + middle + ring up",
    "FIST": "Closed fist",
    "PINKY": "Only the pinky up",
    "ROCK": "Index + pinky up",
}


def bindings_to_form(bindings: Mapping[str, str]) -> dict[str, tuple[str, str]]:
    """Bindings -> {gesture: (action kind, shortcut keys)} for the form."""
    form: dict[str, tuple[str, str]] = {}
    for gesture in rules.REMAPPABLE:
        text = bindings.get(gesture, rules.DEFAULT_BINDINGS[gesture])
        if text.startswith("hotkey:"):
            form[gesture] = ("hotkey", text[len("hotkey:"):])
        else:
            form[gesture] = (text, "")
    return form


def form_to_bindings(form: Mapping[str, tuple[str, str]]) -> tuple[dict[str, str], list[str]]:
    """Form -> (bindings, errors). Errors use the same checks as --gestures."""
    result: dict[str, str] = {}
    for gesture in rules.REMAPPABLE:
        kind, keys = form.get(gesture, ("none", ""))
        if kind == "hotkey":
            # Accept "Ctrl + C" as well as "ctrl+c".
            keys = "+".join(k.strip().lower() for k in keys.split("+") if k.strip())
            result[gesture] = f"hotkey:{keys}"
        else:
            result[gesture] = kind
    return result, rules.binding_errors(result)


def load_saved(path: Path) -> dict[str, str]:
    """Saved bindings merged over the defaults; defaults if the file is missing or broken."""
    try:
        return rules.merge(rules.load_file(path)) if path.exists() else dict(rules.DEFAULT_BINDINGS)
    except rules.BindingError:
        return dict(rules.DEFAULT_BINDINGS)


def load_two_hands(path: Path) -> bool:
    """Whether two-hand zoom is switched on in the saved file (off if missing or broken)."""
    try:
        return path.exists() and rules.load_options(path).get("TWO_HAND_ZOOM") == "on"
    except rules.BindingError:
        return False


def save(path: Path, bindings: Mapping[str, str], two_hands: bool = False) -> None:
    """Write the bindings (and the two-hand switch) atomically, so a crash never leaves half a file."""
    data = {**dict(bindings), "TWO_HAND_ZOOM": "on" if two_hands else "off"}
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def open_window(path: Path) -> int:
    """Show the settings window until it is closed. Returns an exit code."""
    try:
        import tkinter as tk
        from tkinter import messagebox, ttk
    except ImportError:
        print("[spark] the settings window needs Tk (tkinter), which this Python lacks. "
              "Edit gestures.json instead.")
        return 2

    root = tk.Tk()
    root.title("Spark - Gesture settings")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=16)
    frame.grid()

    ttk.Label(frame, text="Choose what each gesture does",
              font=("Segoe UI", 13, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
    ttk.Label(frame, text="Moving, left pinch (click / drag) and open palm (lock) are fixed for safety.",
              foreground="#666").grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 12))

    labels = list(ACTION_LABELS.values())
    kinds = list(ACTION_LABELS)
    rows: dict[str, tuple[tk.StringVar, tk.StringVar, ttk.Entry]] = {}

    def refresh(gesture: str) -> None:
        choice, _, entry = rows[gesture]
        entry.configure(state="normal" if choice.get() == ACTION_LABELS["hotkey"] else "disabled")

    for i, gesture in enumerate(rules.REMAPPABLE, start=2):
        ttk.Label(frame, text=gesture.replace("_", " ").title(),
                  font=("Segoe UI", 10, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Label(frame, text=POSE_HINTS[gesture], foreground="#666").grid(row=i, column=1, sticky="w", padx=(0, 12))
        choice, keys = tk.StringVar(), tk.StringVar()
        box = ttk.Combobox(frame, textvariable=choice, values=labels, state="readonly", width=26)
        box.grid(row=i, column=2, padx=(0, 8))
        entry = ttk.Entry(frame, textvariable=keys, width=18)
        entry.grid(row=i, column=3)
        rows[gesture] = (choice, keys, entry)
        box.bind("<<ComboboxSelected>>", lambda _e, g=gesture: refresh(g))

    def fill(bindings: Mapping[str, str]) -> None:
        for gesture, (kind, keys) in bindings_to_form(bindings).items():
            choice, keyvar, _ = rows[gesture]
            choice.set(ACTION_LABELS.get(kind, ACTION_LABELS["none"]))
            keyvar.set(keys)
            refresh(gesture)

    n = len(rules.REMAPPABLE) + 2
    ttk.Label(frame, text="Shortcut keys: e.g. ctrl+c, alt+tab, win+d (up to 4 keys).",
              foreground="#666").grid(row=n, column=0, columnspan=4, sticky="w", pady=(10, 0))

    ttk.Separator(frame).grid(row=n + 1, column=0, columnspan=4, sticky="ew", pady=(12, 8))
    ttk.Label(frame, text="Two Hand Zoom",
              font=("Segoe UI", 10, "bold")).grid(row=n + 2, column=0, sticky="w", padx=(0, 8))
    ttk.Label(frame, text="Pinch both hands, spread apart / together",
              foreground="#666").grid(row=n + 3, column=0, columnspan=2, sticky="w")
    two_hands = tk.BooleanVar()
    ttk.Checkbutton(frame, text="Turn on two-hand zoom", variable=two_hands).grid(
        row=n + 2, column=2, columnspan=2, sticky="w")
    n += 3

    def on_save() -> None:
        form = {g: (kinds[labels.index(c.get())], k.get()) for g, (c, k, _) in rows.items()}
        bindings, errors = form_to_bindings(form)
        if errors:
            messagebox.showerror("Spark", "Please fix:\n\n" + "\n".join(errors), parent=root)
            return
        try:
            save(path, bindings, two_hands.get())
        except OSError as exc:
            messagebox.showerror("Spark", f"Could not save {path}:\n{exc}", parent=root)
            return
        messagebox.showinfo("Spark", "Saved. A running Spark switches to the new gestures within a second.", parent=root)

    buttons = ttk.Frame(frame)
    buttons.grid(row=n + 1, column=0, columnspan=4, sticky="e", pady=(14, 0))
    def reset() -> None:
        fill(rules.DEFAULT_BINDINGS)
        two_hands.set(False)

    ttk.Button(buttons, text="Reset to defaults", command=reset).grid(row=0, column=0, padx=(0, 8))
    ttk.Button(buttons, text="Save", command=on_save).grid(row=0, column=1)

    fill(load_saved(path))
    two_hands.set(load_two_hands(path))
    root.mainloop()
    return 0

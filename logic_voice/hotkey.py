"""Global hotkey matching.

The filter stores the chord and nothing else. A platform listener, when one
is available, asks the filter on each press and does not keep a key log.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

_MODIFIERS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "option": "alt",
    "opt": "alt",
    "shift": "shift",
    "cmd": "cmd",
    "command": "cmd",
    "meta": "cmd",
}
_NAMED_KEYS = {"space", "tab", "enter", "esc", "escape", "up", "down", "left", "right"}
_FUNCTION_KEY = re.compile(r"f(?:[1-9]|1[0-9]|2[0-4])$")


@dataclass(frozen=True)
class Hotkey:
    key: str
    modifiers: frozenset[str]

    def describe(self) -> str:
        order = ("ctrl", "alt", "shift", "cmd")
        names = [name for name in order if name in self.modifiers]
        names.append(self.key)
        return "+".join(names)


def parse_hotkey(spec: str) -> Hotkey:
    parts = [part.strip().lower() for part in spec.split("+") if part.strip()]
    if len(parts) < 2:
        raise ValueError("hotkey needs a modifier and a key, for example ctrl+alt+l")
    *modifier_names, key = parts
    modifiers: set[str] = set()
    for name in modifier_names:
        if name not in _MODIFIERS:
            raise ValueError(f"unknown modifier {name}")
        modifiers.add(_MODIFIERS[name])
    if not modifiers:
        raise ValueError("hotkey needs at least one modifier")
    if key in _MODIFIERS or not (len(key) == 1 or key in _NAMED_KEYS or _FUNCTION_KEY.match(key)):
        raise ValueError(f"unsupported hotkey key {key}")
    return Hotkey(key, frozenset(modifiers))


class HotkeyFilter:
    """Return True only for the configured chord. Keystrokes are not stored."""

    def __init__(self, hotkey: Hotkey) -> None:
        self.hotkey = hotkey

    def pressed(self, key: str, modifiers: frozenset[str]) -> bool:
        return key.lower() == self.hotkey.key and modifiers == self.hotkey.modifiers


def start_hotkey_listener(spec: str, on_trigger) -> object | None:
    """Start a macOS/global listener. Returns None when pynput is absent.

    The listener is optional. Menu-bar and pedal toggles do not need it.
    Set the hotkey to an empty string to avoid a keyboard hook entirely.
    """
    if not spec.strip():
        return None
    hotkey = parse_hotkey(spec)
    try:
        from pynput import keyboard
    except ImportError:
        logging.getLogger("logic_voice").warning(
            "Global hotkey %s needs pynput, which setup.sh installs on macOS. "
            "The menu bar and the MIDI pedal still toggle listening.",
            spec,
        )
        return None
    filt = HotkeyFilter(hotkey)
    held: set[str] = set()

    def _name(key: object) -> tuple[str | None, bool]:
        if isinstance(key, keyboard.Key):
            label = key.name or ""
            if label in {"ctrl", "ctrl_l", "ctrl_r"}:
                return "ctrl", True
            if label in {"alt", "alt_l", "alt_r", "option"}:
                return "alt", True
            if label in {"shift", "shift_l", "shift_r"}:
                return "shift", True
            if label in {"cmd", "cmd_l", "cmd_r", "command"}:
                return "cmd", True
            return label, False
        char = getattr(key, "char", None)
        if isinstance(char, str) and char:
            return char.lower(), False
        return None, False

    def on_press(key: object) -> None:
        name, is_modifier = _name(key)
        if name is None:
            return
        if is_modifier:
            held.add(name)
            return
        if filt.pressed(name, frozenset(held)):
            on_trigger()

    def on_release(key: object) -> None:
        name, is_modifier = _name(key)
        if is_modifier and name:
            held.discard(name)

    try:
        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.daemon = True
        listener.start()
    except Exception as exc:
        logging.getLogger("logic_voice").warning("Global hotkey did not start: %s", exc)
        return None
    return listener

"""US-layout Logic keystrokes via System Events.

Undo is Command+Z, written as the character z. The script uses that character
with the command modifier. It does not use a hardware scan code, so a German
layout cannot retarget the key. Logic Pro must be the front app or nothing is sent.
"""

from __future__ import annotations

import subprocess

from logic_voice.errors import AppleScriptError

_CHARACTERS = set("abcdefghijklmnopqrstuvwxyz0123456789")
_MODIFIERS = {
    "command": "command",
    "shift": "shift",
    "option": "option",
    "control": "control",
}


def keystroke_script(character: str, modifiers: tuple[str, ...] = ("command",)) -> str:
    if len(character) != 1 or character not in _CHARACTERS:
        raise ValueError("keystroke character must be one US letter or digit")
    if any(modifier not in _MODIFIERS for modifier in modifiers):
        raise ValueError("modifiers must be command, shift, option, or control")
    if modifiers:
        using = " using {" + ", ".join(f"{_MODIFIERS[name]} down" for name in modifiers) + "}"
    else:
        using = ""
    # Character keystroke only. Logic is checked before the key is sent.
    return (
        'tell application "System Events"\n'
        "    set frontApp to name of first application process whose frontmost is true\n"
        '    if frontApp is not "Logic Pro" and frontApp is not "Logic Pro X" then\n'
        '        return "not_frontmost"\n'
        "    end if\n"
        "    tell process frontApp\n"
        f'        keystroke "{character}"{using}\n'
        "    end tell\n"
        "end tell"
    )


def undo_script() -> str:
    return keystroke_script("z", ("command",))


def run_osascript(script: str) -> str:
    """Run a script we generated. The argument list is not a shell."""
    completed = subprocess.run(
        ["osascript", "-e", script],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or "osascript failed"
        raise AppleScriptError(message)
    return completed.stdout.strip()

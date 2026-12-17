"""Undo is a US character keystroke, and only when Logic is frontmost."""

from pathlib import Path

import pytest

from logic_voice.applescript import keystroke_script, undo_script

ROOT = Path(__file__).resolve().parents[1]


def test_undo_uses_the_character_z():
    script = undo_script()
    assert 'keystroke "z"' in script
    assert "command down" in script
    assert 'frontApp is not "Logic Pro"' in script
    assert "Logic Pro X" in script
    assert "not_frontmost" in script
    assert "key code" not in script.lower()
    source = (ROOT / "logic_voice" / "applescript.py").read_text().lower()
    assert "key code" not in source


def test_scan_codes_and_non_us_characters_are_refused():
    with pytest.raises(ValueError):
        keystroke_script("ö")
    with pytest.raises(ValueError):
        keystroke_script("zz")
    with pytest.raises(ValueError):
        keystroke_script("")
    with pytest.raises(ValueError):
        keystroke_script("z", ("keycode",))
    with pytest.raises(ValueError):
        keystroke_script("z", ("command", "scan"))
    plain = keystroke_script("z", ())
    assert 'keystroke "z"' in plain
    assert "using" not in plain

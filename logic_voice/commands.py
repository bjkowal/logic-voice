"""Offline phrase table.

Every spoken command is an exact phrase or one of the bar/loop/marker patterns.
The same table feeds the parser, the Vosk grammar, and the cheat sheet.
"""

from __future__ import annotations

import re

from logic_voice.actions import Action, validate_action_object
from logic_voice.textutil import normalize_transcript

EXACT: dict[str, Action] = {}

_GO_TO_BAR = re.compile(r"^go to bar (\d+)$")
_LOOP_RANGE = re.compile(r"^loop (\d+) to (\d+)$")
_LOOP_BARS = re.compile(r"^loop (\d+) (?:bar|bars)$")
_MARKER = re.compile(r"^go to marker (\d+)$")


def _add(phrases: tuple[str, ...], action: Action) -> None:
    validate_action_object(action.as_dict())
    for phrase in phrases:
        if phrase in EXACT:
            raise RuntimeError(f"duplicate voice phrase: {phrase}")
        EXACT[phrase] = action


_add(("play",), Action("play"))
_add(("stop", "abort", "abort take"), Action("stop"))
_add(("record", "start recording"), Action("record"))
_add(
    (
        "go to beginning",
        "go to the beginning",
        "go to start",
        "go to the start",
        "start",
        "from the top",
    ),
    Action("go_to_beginning"),
)
_add(("undo",), Action("undo"))
_add(("again", "go again", "redo take"), Action("redo_take"))
_add(("metronome", "click"), Action("metronome"))
_add(("count in",), Action("count_in"))
_add(("loop on",), Action("cycle_on"))
_add(("loop off",), Action("cycle_off"))
_add(("cycle",), Action("cycle"))
_add(("create marker",), Action("create_marker"))
_add(("delete marker",), Action("delete_marker"))
_add(("next marker",), Action("next_marker"))
_add(("previous marker",), Action("previous_marker"))
_add(("new audio track",), Action("new_audio_track"))
_add(("delete track",), Action("delete_track"))
_add(("next track",), Action("next_track"))
_add(("previous track",), Action("previous_track"))
_add(("mute",), Action("mute"))
_add(("solo",), Action("solo"))
_add(("arm", "record enable"), Action("record_enable"))
_add(("input monitoring",), Action("input_monitoring"))
_add(("louder",), Action("volume", level="louder"))
_add(("much louder",), Action("volume", level="much_louder"))
_add(("quieter",), Action("volume", level="quieter"))
_add(("much quieter",), Action("volume", level="much_quieter"))
_add(("next take",), Action("next_take"))
_add(("previous take",), Action("previous_take"))
_add(("flatten takes",), Action("flatten_takes"))
_add(("delete take",), Action("delete_take"))
_add(("discard recording", "discard take"), Action("discard_recording"))
_add(("select all",), Action("select_all_regions"))
_add(("locators by marker",), Action("locators_by_marker"))
_add(("sleep",), Action("sleep"))
_add(("wake up",), Action("wake_up"))


def parse_phrase(text: str) -> Action | None:
    """Parse an already-normalized phrase with digits, not number words."""
    found = EXACT.get(text)
    if found is not None:
        return found
    match = _GO_TO_BAR.match(text)
    if match:
        bar = int(match.group(1))
        if 1 <= bar <= 9999:
            return Action("go_to_bar", bar=bar)
        return None
    match = _LOOP_RANGE.match(text)
    if match:
        start, end = int(match.group(1)), int(match.group(2))
        if 1 <= start < end <= 9999:
            return Action("loop_range", start_bar=start, end_bar=end)
        return None
    match = _LOOP_BARS.match(text)
    if match:
        bars = int(match.group(1))
        if 1 <= bars <= 512:
            return Action("loop_bars", bars=bars)
        return None
    match = _MARKER.match(text)
    if match:
        index = int(match.group(1))
        if 1 <= index <= 20:
            return Action("go_to_marker", index=index)
        return None
    return None


def parse_transcript(text: str) -> Action | None:
    """Normalize a raw transcript and parse one command. Wake words are kept."""
    return parse_phrase(normalize_transcript(text))


def strip_wake(text: str, wake_words: tuple[str, ...]) -> tuple[str, bool]:
    """Remove leading wake words. The longest word wins on each pass."""
    current = text
    had_wake = False
    while current:
        matched = False
        for word in sorted(wake_words, key=len, reverse=True):
            if current == word:
                return "", True
            prefix = word + " "
            if current.startswith(prefix):
                current = current[len(prefix) :]
                had_wake = True
                matched = True
                break
        if not matched:
            break
    return current, had_wake

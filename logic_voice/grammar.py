"""Restricted Vosk grammar.

The recognizer may only emit a known command, a wake word, or ``[unk]``.
Guitar, singing, and playback therefore collapse to ``[unk]`` instead of a
near-miss command. This module only builds the JSON list; it does not load Vosk.
"""

from __future__ import annotations

import json

from logic_voice.commands import EXACT
from logic_voice.textutil import number_to_words


def build_phrases(
    wake_words: tuple[str, ...],
    *,
    max_bar: int = 64,
    max_marker: int = 20,
    loop_max: int = 32,
    word_limit: int = 20,
) -> list[str]:
    if max_bar < 1 or max_marker < 1 or max_marker > 20 or loop_max < 1:
        raise ValueError("grammar limits are out of range")
    phrases: set[str] = {"[unk]"}
    for word in wake_words:
        cleaned = word.strip().lower()
        if cleaned:
            phrases.add(cleaned)
    bare: set[str] = set(EXACT)
    for bar in range(1, max_bar + 1):
        bare.add(f"go to bar {bar}")
        if bar <= 999:
            bare.add(f"go to bar {number_to_words(bar)}")
    for index in range(1, max_marker + 1):
        bare.add(f"go to marker {index}")
        if index <= word_limit:
            bare.add(f"go to marker {number_to_words(index)}")
    for bars in range(1, loop_max + 1):
        unit = "bar" if bars == 1 else "bars"
        bare.add(f"loop {bars} {unit}")
        bare.add(f"loop {bars} bars")
        if bars <= word_limit:
            bare.add(f"loop {number_to_words(bars)} {unit}")
            bare.add(f"loop {number_to_words(bars)} bars")
        for end in range(bars + 1, loop_max + 1):
            bare.add(f"loop {bars} to {end}")
            if bars <= word_limit and end <= word_limit:
                bare.add(f"loop {number_to_words(bars)} to {number_to_words(end)}")
    for phrase in bare:
        phrases.add(phrase)
        for word in wake_words:
            cleaned = word.strip().lower()
            if cleaned and phrase != cleaned:
                phrases.add(f"{cleaned} {phrase}")
    return sorted(phrases)


def grammar_json(phrases: list[str]) -> str:
    if "[unk]" not in phrases:
        raise ValueError("Vosk grammar must include [unk]")
    return json.dumps(phrases)

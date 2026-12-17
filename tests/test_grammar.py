"""Restricted command grammar."""

import json

from logic_voice.commands import EXACT
from logic_voice.grammar import build_phrases, grammar_json


def test_grammar_is_closed_and_contains_commands():
    phrases = build_phrases(("hey logic", "computer"), max_bar=64, loop_max=32, word_limit=20)
    blob = set(phrases)
    assert "[unk]" in blob
    assert "hey logic" in blob
    assert "computer" in blob
    assert "play" in blob
    assert "stop" in blob
    assert "again" in blob
    assert "go again" in blob
    assert "redo take" in blob
    assert "discard take" in blob
    assert "previous take" in blob
    assert "next take" in blob
    assert "hey logic play" in blob
    assert "go to bar 12" in blob
    assert "go to bar twelve" in blob
    assert "go to marker 1" in blob
    assert "go to marker 20" in blob
    assert "loop 4 to 8" in blob
    assert "loop four to eight" in blob
    assert "loop 4 bars" in blob
    for phrase in EXACT:
        assert phrase in blob
    assert "strawberry" not in blob
    assert "play the guitar" not in blob
    assert "hello" not in blob
    assert "hey logic [unk]" not in blob
    parsed = json.loads(grammar_json(phrases))
    assert parsed[0] == "[unk]" or "[unk]" in parsed
    assert all(isinstance(item, str) and item for item in parsed)


def test_grammar_rejects_bad_limits():
    try:
        build_phrases(("hey logic",), max_marker=21)
    except ValueError:
        return
    raise AssertionError("marker grammar cannot exceed the 20 CC slots")

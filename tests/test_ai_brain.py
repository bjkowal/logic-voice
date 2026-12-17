"""AI brain allowlist. These tests never open a socket."""

import json

import pytest

from logic_voice.actions import ALLOWLIST, allowlist_prompt, validate_payload
from logic_voice.ai_brain import AIBrain, build_request
from logic_voice.compile import MidiCCEvent
from logic_voice.config import AppConfig
from logic_voice.engine import Engine
from logic_voice.errors import AIDisabled, ValidationError


def _ollama(payload: dict):
    def transport(request):
        transport.calls.append(request)
        return {"message": {"content": json.dumps(payload)}}

    transport.calls = []
    return transport


def test_disabled_brain_does_not_call_transport():
    calls = []

    def transport(request):
        calls.append(request)
        raise AssertionError("transport was called")

    brain = AIBrain(enabled=False, transport=transport)
    with pytest.raises(AIDisabled):
        brain.interpret("set a loop and record")
    assert calls == []


def test_prompt_lists_the_allowlist_and_forbids_shell():
    prompt = allowlist_prompt()
    for name in ALLOWLIST:
        assert name in prompt
    assert "shell" in prompt
    assert "keystroke" in prompt


def test_valid_plan_and_markdown_fence():
    brain = AIBrain(
        enabled=True,
        transport=_ollama(
            {
                "actions": [
                    {"action": "loop_range", "start_bar": 12, "end_bar": 16},
                    {"action": "metronome"},
                    {"action": "record"},
                ]
            }
        ),
    )
    actions = brain.interpret(
        "set a four bar loop starting at bar twelve, turn on the click, and hit record"
    )
    assert [action.name for action in actions] == ["loop_range", "metronome", "record"]
    fenced = AIBrain(
        enabled=True,
        provider="openai",
        transport=lambda request: {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"actions": [{"action": "play"}]}\n```',
                    }
                }
            ]
        },
    )
    played = fenced.interpret("play now")
    assert played[0].name == "play"


def test_unsafe_payloads_are_rejected():
    samples = [
        {"actions": [{"action": "shell", "command": "rm -rf /"}]},
        {"actions": [{"action": "keystroke", "keys": "command+q"}]},
        {"actions": [{"action": "raw_midi", "bytes": "F0"}]},
        {"actions": [{"action": "osascript", "script": "beep"}]},
        {"actions": [{"action": "play", "cc": 1}]},
        {"actions": [{"action": "go_to_bar", "bar": True}]},
        {"actions": [{"action": "go_to_bar", "bar": 0}]},
        {"actions": [{"action": "go_to_marker", "index": 21}]},
        {"actions": [{"action": "go_to_marker", "index": 0}]},
        {"actions": [{"action": "loop_range", "start_bar": 8, "end_bar": 4}]},
        {"actions": [{"action": "volume", "level": "max"}]},
        {"actions": "play"},
        {"actions": [{"action": "play"}], "shell": "nope"},
        ["play"],
    ]
    for payload in samples:
        with pytest.raises(ValidationError):
            validate_payload(payload)


def test_engine_asks_ai_only_after_wake_and_never_for_unk():
    transport = _ollama(
        {
            "actions": [
                {"action": "loop_range", "start_bar": 12, "end_bar": 16},
                {"action": "metronome"},
                {"action": "record"},
            ]
        }
    )
    brain = AIBrain(enabled=True, transport=transport)
    engine = Engine(AppConfig.defaults(), ai=brain)
    engine.session.set_listening(True, "test")
    blocked = engine.handle_transcript(
        "set a four bar loop starting at bar twelve, turn on the click, and hit record",
        now=0,
    )
    assert blocked.status == "ignored_wake"
    assert transport.calls == []
    unk = engine.handle_transcript("[unk]", now=1)
    assert unk.status == "ignored_unk"
    assert transport.calls == []
    engine.session.wake_enabled = False
    engine.session.recording = True
    during_take = engine.handle_transcript("turn on the click and hit record", now=2)
    assert during_take.status == "ignored_recording_guard"
    assert transport.calls == []
    engine.session.recording = False
    result = engine.handle_transcript(
        "set a four bar loop starting at bar twelve, turn on the click, and hit record",
        now=3,
    )
    assert result.status == "command"
    assert result.source == "ai"
    assert [action.name for action in result.actions] == ["loop_range", "metronome", "record"]
    numbers = [event.cc for event in result.events if isinstance(event, MidiCCEvent)]
    assert 28 in numbers and 45 in numbers and 76 in numbers
    assert len(transport.calls) == 1
    assert transport.calls[0].url.endswith("/api/chat")


def test_engine_rejects_shell_from_the_model():
    brain = AIBrain(
        enabled=True,
        transport=lambda request: {
            "message": {"content": json.dumps({"actions": [{"action": "shell", "command": "id"}]})}
        },
    )
    engine = Engine(AppConfig.defaults(), ai=brain)
    engine.session.set_listening(True, "test")
    engine.session.wake_enabled = False
    result = engine.handle_transcript("please do something unusual", now=0)
    assert result.status == "ai_rejected"
    assert result.events == ()


def test_request_builder_puts_the_key_in_a_header_only():
    ollama = build_request(
        provider="ollama",
        base_url="http://127.0.0.1:11434",
        model="llama3.2",
        api_key="",
        transcript="play",
    )
    assert ollama.url == "http://127.0.0.1:11434/api/chat"
    assert "Authorization" not in ollama.headers
    openai = build_request(
        provider="openai",
        base_url="http://127.0.0.1:8080/v1",
        model="local",
        api_key="test-key",
        transcript="play",
    )
    assert openai.url == "http://127.0.0.1:8080/v1/chat/completions"
    assert openai.headers["Authorization"] == "Bearer test-key"
    assert "test-key" not in openai.url
    anthropic = build_request(
        provider="anthropic",
        base_url="https://api.anthropic.com",
        model="claude",
        api_key="test-key",
        transcript="play",
    )
    assert anthropic.headers["x-api-key"] == "test-key"
    assert "test-key" not in anthropic.url

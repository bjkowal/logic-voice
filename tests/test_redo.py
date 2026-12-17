"""Compiled Logic plans, including the one-phrase redo."""

from dataclasses import replace

import pytest

from logic_voice.actions import ALLOWLIST, Action
from logic_voice.compile import (
    CompileSettings,
    DelayEvent,
    KeystrokeEvent,
    MidiCCEvent,
    MidiSysExEvent,
    compile_actions,
)
from logic_voice.config import AppConfig
from logic_voice.engine import Engine
from logic_voice.player import EventPlayer
from logic_voice.transport import TransportMemory, remember


def settings(**kwargs) -> CompileSettings:
    base = CompileSettings()
    return replace(base, **kwargs)


def ccs(events) -> list[int]:
    return [event.cc for event in events if isinstance(event, MidiCCEvent)]


def test_direct_commands_and_takes_are_not_swapped():
    memory = TransportMemory()
    plan = settings()
    play = compile_actions((Action("play"),), memory=memory, bpm=120, settings=plan)
    assert len(play) == 1
    assert play[0].to_bytes() == bytes([0xBF, 40, 127])
    previous = compile_actions((Action("previous_take"),), memory=memory, bpm=120, settings=plan)
    nxt = compile_actions((Action("next_take"),), memory=memory, bpm=120, settings=plan)
    assert previous[0].cc == 38
    assert nxt[0].cc == 39
    louder = compile_actions((Action("volume", level="louder"),), memory=memory, bpm=120, settings=plan)
    assert louder[0].to_bytes() == bytes([0xBF, 35, 10])
    marker = compile_actions((Action("go_to_marker", index=1),), memory=memory, bpm=120, settings=plan)
    assert marker[0].cc == 56
    last = compile_actions((Action("go_to_marker", index=20),), memory=memory, bpm=120, settings=plan)
    assert last[0].cc == 75


def test_go_to_bar_and_loop_macro():
    memory = TransportMemory()
    plan = settings(event_gap_s=0.15)
    events = compile_actions((Action("go_to_bar", bar=1),), memory=memory, bpm=120, settings=plan)
    assert isinstance(events[0], MidiSysExEvent)
    assert events[0].data[7:12] == bytes([1, 0, 0, 0, 0])
    loop = compile_actions(
        (Action("loop_range", start_bar=4, end_bar=8),),
        memory=memory,
        bpm=120,
        settings=plan,
    )
    real = [event for event in loop if not isinstance(event, DelayEvent)]
    assert isinstance(real[0], MidiSysExEvent) and real[0].data[9] == 6
    assert real[1].cc == 76
    assert isinstance(real[2], MidiSysExEvent) and real[2].data[9] == 14
    assert real[3].cc == 77
    assert real[4].cc == 52
    assert isinstance(real[5], MidiSysExEvent) and real[5].data[9] == 6
    assert all(isinstance(event, DelayEvent) and event.seconds == pytest.approx(0.15) for event in loop[1::2])


def test_second_loop_on_does_not_toggle_cycle_off():
    memory = TransportMemory(cycle_on=False)
    plan = settings()
    first = compile_actions((Action("cycle_on"),), memory=memory, bpm=120, settings=plan)
    assert ccs(first) == [52]
    remember(memory, None, Action("cycle_on"), "auto")
    second = compile_actions((Action("cycle_on"),), memory=memory, bpm=120, settings=plan)
    assert second == []
    loop = compile_actions(
        (Action("loop_range", start_bar=1, end_bar=5),),
        memory=memory,
        bpm=120,
        settings=plan,
    )
    assert 52 not in ccs(loop)


def test_redo_discard_cc_with_gaps_and_fallback_rewind():
    events = compile_actions(
        (Action("redo_take"),),
        memory=TransportMemory(),
        bpm=120,
        settings=settings(redo_event_gap_s=0.2, redo_discard_mode="discard_cc", redo_rewind="auto"),
    )
    assert [type(event) for event in events] == [
        MidiCCEvent,
        DelayEvent,
        MidiCCEvent,
        DelayEvent,
        MidiCCEvent,
        DelayEvent,
        MidiCCEvent,
    ]
    assert ccs(events) == [47, 80, 33, 45]
    assert all(event.seconds == pytest.approx(0.2) for event in events if isinstance(event, DelayEvent))
    assert all(event.value == 127 for event in events if isinstance(event, MidiCCEvent))


def test_redo_undo_mode_uses_command_z_not_cc_80():
    events = compile_actions(
        (Action("redo_take"),),
        memory=TransportMemory(last_punch_bar=9),
        bpm=120,
        settings=settings(redo_discard_mode="undo", redo_rewind="last_punch"),
    )
    assert 80 not in ccs(events)
    assert ccs(events)[0] == 47 and ccs(events)[-1] == 45
    keys = [event for event in events if isinstance(event, KeystrokeEvent)]
    assert len(keys) == 1
    assert 'keystroke "z"' in keys[0].script
    assert "command down" in keys[0].script
    sysex = [event for event in events if isinstance(event, MidiSysExEvent)]
    assert len(sysex) == 1
    # Bar 9 at 120 BPM, 4/4, 1 hour offset is 01:00:16:00.
    assert sysex[0].data[7:12] == bytes([1, 0, 16, 0, 0])


def test_redo_auto_prefers_cycle_start():
    memory = TransportMemory(cycle_on=True, cycle_start_bar=5, last_punch_bar=9)
    events = compile_actions(
        (Action("redo_take"),),
        memory=memory,
        bpm=120,
        settings=settings(redo_rewind="auto"),
    )
    sysex = [event for event in events if isinstance(event, MidiSysExEvent)]
    assert sysex[0].data[7:12] == bytes([1, 0, 8, 0, 0])
    beginning = compile_actions(
        (Action("redo_take"),),
        memory=memory,
        bpm=120,
        settings=settings(redo_rewind="beginning"),
    )
    assert ccs(beginning) == [47, 80, 33, 45]
    assert not any(isinstance(event, MidiSysExEvent) for event in beginning)


def test_every_allowlisted_action_has_a_plan():
    samples = {
        "go_to_bar": Action("go_to_bar", bar=2),
        "loop_range": Action("loop_range", start_bar=1, end_bar=5),
        "loop_bars": Action("loop_bars", bars=4),
        "go_to_marker": Action("go_to_marker", index=3),
        "volume": Action("volume", level="quieter"),
    }
    for name in ALLOWLIST:
        action = samples.get(name, Action(name))
        compile_actions((action,), memory=TransportMemory(), bpm=120, settings=settings())


def test_player_keeps_delay_between_messages():
    sent = []
    slept = []
    scripts = []
    player = EventPlayer(send_midi=sent.append, run_script=scripts.append, sleep=slept.append)
    events = compile_actions(
        (Action("redo_take"),),
        memory=TransportMemory(),
        bpm=120,
        settings=settings(redo_event_gap_s=0.15),
    )
    player.play(events)
    assert slept == [0.15, 0.15, 0.15]
    assert sent[0][1] == 47
    assert sent[1][1] == 80
    assert sent[-1][1] == 45


def test_engine_redo_and_guard_update_recording_state():
    engine = Engine(AppConfig.defaults())
    engine.session.set_listening(True, "test")
    engine.session.wake_enabled = False
    recorded = engine.handle_transcript("record", now=0)
    assert recorded.actions[0].name == "record"
    assert engine.session.recording is True
    assert engine.handle_transcript("play", now=2).status == "ignored_recording_guard"
    again = engine.handle_transcript("again", now=4)
    assert again.actions[0].name == "redo_take"
    assert ccs(again.events) == [47, 80, 33, 45]
    assert engine.session.recording is True
    assert engine.handle_transcript("stop", now=6).actions[0].name == "stop"
    assert engine.session.recording is False


def test_engine_cycle_memory_and_loop_phrase():
    engine = Engine(AppConfig.defaults())
    engine.session.set_listening(True, "test")
    engine.session.wake_enabled = False
    first = engine.handle_transcript("loop on", now=0)
    assert ccs(first.events) == [52]
    second = engine.handle_transcript("loop on", now=2)
    assert second.events == ()
    assert engine.memory.cycle_on is True
    loop = engine.handle_transcript("loop 4 to 8", now=4)
    assert 76 in ccs(loop.events) and 77 in ccs(loop.events)
    assert 52 not in ccs(loop.events)
    assert engine.memory.cycle_start_bar == 4
    assert engine.memory.current_bar == 4

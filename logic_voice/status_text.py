"""Plain-text status, cheat sheet, and doctor report."""

from __future__ import annotations

from pathlib import Path

from logic_voice.actions import Action
from logic_voice.commands import EXACT, parse_phrase, strip_wake
from logic_voice.compile import (
    CompileSettings,
    DelayEvent,
    Event,
    KeystrokeEvent,
    MidiCCEvent,
    MidiSysExEvent,
    compile_actions,
)
from logic_voice.config import AppConfig
from logic_voice.grammar import build_phrases
from logic_voice.midi_map import CC, VOLUME_VALUES
from logic_voice.session import VoiceSession
from logic_voice.textutil import normalize_transcript
from logic_voice.transport import TransportMemory, remember


def listening_menu_label(on: bool) -> str:
    return "Stop Listening" if on else "Start Listening"


def menubar_title(listening: bool, recording: bool) -> str:
    if not listening:
        return "○ LV"
    if recording:
        return "● REC"
    return "● LV"


def format_status(state: dict[str, object]) -> str:
    mic = "open" if state.get("mic_open") else "closed"
    lines = [
        f"Listening: {'ON' if state.get('listening') else 'OFF'} (microphone {mic})",
        f"Wake word: {'ON' if state.get('wake') else 'OFF'}",
        f"Asleep: {'yes' if state.get('asleep') else 'no'}",
        (
            "Recording guard: "
            + ("ON" if state.get("guard") else "OFF")
            + (" (take rolling)" if state.get("recording") else " (idle)")
        ),
        f"AI brain: {'on' if state.get('ai') else 'off'}",
        f"Tempo: {state.get('bpm')} BPM",
        f"Pedal: {state.get('pedal')}",
        f"Input: {state.get('device') if state.get('device') is not None else 'system default'}",
        f"Last heard: {state.get('transcript') or '—'}",
        f"Last action: {state.get('action') or '—'}",
        f"Last status: {state.get('status') or '—'}",
    ]
    return "\n".join(lines)


def format_events(events: list[Event] | tuple[Event, ...]) -> str:
    lines = []
    for event in events:
        if isinstance(event, MidiCCEvent):
            lines.append(
                f"CC ch {event.channel} cc {event.cc} value {event.value} "
                f"{event.label} [{event.to_bytes().hex(' ')}]"
            )
        elif isinstance(event, MidiSysExEvent):
            lines.append(f"MMC {event.label} [{event.data.hex(' ')}]")
        elif isinstance(event, DelayEvent):
            lines.append(f"wait {event.seconds:.3f}s")
        elif isinstance(event, KeystrokeEvent):
            lines.append(f"keystroke {event.label}")
    return "\n".join(lines)


def format_result(status: str, action: str, events: tuple | list = ()) -> str:
    text = f"{status}: {action or '—'}"
    rendered = format_events(events)
    if rendered:
        return text + "\n" + rendered
    return text


def midi_hint(action: Action) -> str:
    direct = {
        "play": "play",
        "stop": "stop",
        "record": "record",
        "go_to_beginning": "go_to_beginning",
        "metronome": "metronome",
        "count_in": "count_in",
        "cycle": "cycle",
        "cycle_on": "cycle",
        "cycle_off": "cycle",
        "create_marker": "create_marker",
        "delete_marker": "delete_marker",
        "next_marker": "next_marker",
        "previous_marker": "previous_marker",
        "new_audio_track": "new_audio_track",
        "delete_track": "delete_track",
        "next_track": "next_track",
        "previous_track": "previous_track",
        "mute": "mute",
        "solo": "solo",
        "record_enable": "record_enable",
        "input_monitoring": "input_monitoring",
        "next_take": "next_take",
        "previous_take": "previous_take",
        "flatten_takes": "flatten_takes",
        "delete_take": "delete_take",
        "discard_recording": "discard_recording",
        "select_all_regions": "select_all_regions",
        "locators_by_marker": "locators_by_marker",
    }
    if action.name in direct:
        return f"CC {CC[direct[action.name]]}"
    if action.name == "volume" and action.level in VOLUME_VALUES:
        return f"CC {CC['relative_volume']} = {VOLUME_VALUES[action.level]}"
    if action.name == "go_to_marker":
        return "CC 56-75"
    if action.name == "go_to_bar":
        return "MMC locate"
    if action.name in {"loop_range", "loop_bars"}:
        return "MMC + CC 76/77/52"
    if action.name == "undo":
        return "Cmd+Z"
    if action.name == "redo_take":
        return "stop, discard, rewind, record"
    if action.name in {"sleep", "wake_up"}:
        return "local only"
    return ""


def cheat_sheet() -> str:
    lines = [
        "Logic Voice commands",
        "",
        "Wake word is on by default. Say it, then the command, or in one breath.",
        'Stop always works, including while the app is waiting for the wake word.',
        "While a take is recording, only stop, abort, again, go again, redo take,",
        "and discard take are accepted.",
        "",
        "Previous Take is CC 38. Next Take is CC 39.",
        "",
        f"{'Phrase':<24} {'Action':<42} MIDI",
    ]
    for phrase in sorted(EXACT):
        action = EXACT[phrase]
        lines.append(f"{phrase:<24} {action.describe():<42} {midi_hint(action)}")
    lines.extend(
        [
            f"{'go to bar N':<24} {'go to bar':<42} MMC locate",
            f"{'loop N to M':<24} {'left bar N, right bar M, cycle, back to N':<42} MMC + CC 76/77/52",
            f"{'loop N bars':<24} {'cycle of N bars from the current bar':<42} MMC + CC 76/77/52",
            f"{'go to marker N':<24} {'markers 1 through 20':<42} CC 56-75",
            "",
            "again / go again / redo take stops, discards the take, rewinds, and records.",
            "Default discard is CC 80. Config redo.discard_mode undo uses Stop then Cmd+Z.",
        ]
    )
    return "\n".join(lines)


def doctor_report(config: AppConfig, env: dict[str, str] | object) -> str:
    mapping = env if isinstance(env, dict) else dict(env)
    lines = [
        "Logic Voice doctor",
        f"AI brain: {'on' if config.ai.enabled else 'off'}",
    ]
    if config.ai.enabled:
        key_name = config.ai.api_key_env
        lines.append(f"AI provider: {config.ai.provider}")
        lines.append(f"AI endpoint: {config.ai.base_url}")
        lines.append(f"API key ({key_name}): {'set' if mapping.get(key_name) else 'not set'}")
        lines.append(
            "Only a phrase that already passed the wake word and is not an offline command "
            "is sent to that endpoint. [unk] is never sent."
        )
    else:
        lines.append("No network: the AI brain is off, and Logic Voice will not open a connection.")
    model = Path(config.vosk.model_path)
    phrases = build_phrases(
        config.wake.words,
        max_bar=config.vosk.max_bar,
        loop_max=config.vosk.loop_max,
        word_limit=config.vosk.word_limit,
    )
    lines.extend(
        [
            f"Wake word: {'on' if config.wake.enabled else 'off'} ({', '.join(config.wake.words)})",
            f"Recording guard: {'on' if config.recording_guard else 'off'}",
            f"Listening on launch: {'yes' if config.listening_on_launch else 'no'}",
            f"Hotkey: {config.hotkey or 'disabled (no keyboard hook)'}",
            f"MIDI out: {config.midi.out_port} channel {config.midi.channel}",
            (
                f"Tempo: MIDI clock on {config.midi.clock_port}, "
                f"fallback {config.midi.fallback_bpm:g} BPM, {config.midi.fps} fps, "
                f"SMPTE offset {config.midi.smpte_offset_hours}h"
            ),
            (
                f"Redo: {config.redo.discard_mode}, rewind {config.redo.rewind}, "
                f"gap {config.redo.event_gap_s:.2f}s"
            ),
            "Logic preferences: this app never reads or writes com.apple.logic.pro.cs.",
            f"Vosk model: {'found' if model.is_dir() else 'missing'} ({config.vosk.model_path})",
            f"Command grammar: {len(phrases)} phrases, including [unk]",
            f"Microphone gate: {config.audio.vad}",
        ]
    )
    return "\n".join(lines)


def explain_phrase(config: AppConfig, phrase: str) -> str:
    """Show what a phrase would do. Does not open MIDI, the mic, or a socket."""
    session = VoiceSession(
        wake_enabled=config.wake.enabled,
        wake_words=config.wake.words,
        stop_words=config.wake.stop_words,
        armed_window_s=config.wake.armed_window_s,
        cooldown_s=config.debounce_s,
        recording_guard=config.recording_guard,
    )
    session.set_listening(True, "parse")
    memory = TransportMemory(cycle_on=config.midi.assume_cycle_on)
    outcome = session.interpret(phrase, now=0.0)
    lines = [f"status: {outcome.status}"]
    if outcome.detail:
        lines.append(f"detail: {outcome.detail}")
    if outcome.status == "command" and outcome.actions:
        settings = _settings(config)
        events = compile_actions(
            outcome.actions,
            memory=memory,
            bpm=config.midi.fallback_bpm,
            settings=settings,
        )
        for action in outcome.actions:
            remember(memory, session, action, settings.redo_rewind)
        lines.append("actions: " + ", ".join(action.describe() for action in outcome.actions))
        rendered = format_events(events)
        if rendered:
            lines.append(rendered)
        return "\n".join(lines)
    normalized = normalize_transcript(phrase)
    stripped, had_wake = strip_wake(normalized, config.wake.words)
    candidate = parse_phrase(stripped if had_wake else normalized)
    if outcome.status == "ignored_wake" and candidate is not None:
        lines.append(f"if the wake window is open, this is: {candidate.describe()} ({midi_hint(candidate)})")
    elif outcome.status == "unrecognized":
        if config.ai.enabled:
            lines.append("The offline parser missed it. With the AI brain on, a live listen would ask the endpoint.")
        else:
            lines.append("The offline parser missed it. The AI brain is off, so nothing is sent.")
    elif outcome.status == "armed":
        lines.append("Wake word only. The next command in the window will run.")
    return "\n".join(lines)


def _settings(config: AppConfig) -> CompileSettings:
    return CompileSettings(
        channel=config.midi.channel,
        beats_per_bar=config.midi.beats_per_bar,
        fps=config.midi.fps,
        smpte_offset_hours=config.midi.smpte_offset_hours,
        mmc_device_id=config.midi.mmc_device_id,
        event_gap_s=config.midi.event_gap_s,
        redo_event_gap_s=config.redo.event_gap_s,
        redo_discard_mode=config.redo.discard_mode,
        redo_rewind=config.redo.rewind,
    )

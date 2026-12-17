"""Turn allowlisted actions into MIDI and one Undo keystroke.

Gaps sit between events so Logic can learn each one. The redo macro is
stop, discard (CC 80 or Undo), rewind, record. Nothing here opens a port.
"""

from __future__ import annotations

from dataclasses import dataclass

from logic_voice.actions import Action
from logic_voice.applescript import undo_script
from logic_voice.midi_map import CC, VOLUME_VALUES, cc_bytes, marker_cc
from logic_voice.timecode import locate_bar_sysex
from logic_voice.transport import TransportMemory, choose_rewind, loop_bars_bounds

DIRECT_CC = {
    "play": "play",
    "stop": "stop",
    "record": "record",
    "go_to_beginning": "go_to_beginning",
    "metronome": "metronome",
    "count_in": "count_in",
    "cycle": "cycle",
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


@dataclass(frozen=True)
class CompileSettings:
    channel: int = 16
    beats_per_bar: int = 4
    fps: int = 25
    smpte_offset_hours: int = 1
    mmc_device_id: int = 0x7F
    event_gap_s: float = 0.15
    redo_event_gap_s: float = 0.15
    redo_discard_mode: str = "discard_cc"
    redo_rewind: str = "auto"


@dataclass(frozen=True)
class MidiCCEvent:
    cc: int
    value: int
    channel: int
    label: str

    def to_bytes(self) -> bytes:
        return cc_bytes(self.cc, self.value, self.channel)


@dataclass(frozen=True)
class MidiSysExEvent:
    data: bytes
    label: str


@dataclass(frozen=True)
class KeystrokeEvent:
    script: str
    label: str


@dataclass(frozen=True)
class DelayEvent:
    seconds: float


Event = MidiCCEvent | MidiSysExEvent | KeystrokeEvent | DelayEvent


def with_gaps(steps: list[Event], gap: float) -> list[Event]:
    if gap <= 0 or len(steps) < 2:
        return list(steps)
    output: list[Event] = []
    for index, step in enumerate(steps):
        if index:
            output.append(DelayEvent(gap))
        output.append(step)
    return output


def compile_actions(
    actions: tuple[Action, ...] | list[Action],
    *,
    memory: TransportMemory,
    bpm: float,
    settings: CompileSettings,
) -> list[Event]:
    output: list[Event] = []
    for action in actions:
        group = compile_one(action, memory=memory, bpm=bpm, settings=settings)
        gap = settings.redo_event_gap_s if action.name == "redo_take" else settings.event_gap_s
        group = with_gaps(group, gap)
        if output and group:
            output.append(DelayEvent(settings.event_gap_s))
        output.extend(group)
    return output


def compile_one(
    action: Action,
    *,
    memory: TransportMemory,
    bpm: float,
    settings: CompileSettings,
) -> list[Event]:
    if action.name in DIRECT_CC:
        return [_cc(DIRECT_CC[action.name], settings, action.name.replace("_", " "))]
    if action.name == "volume":
        if action.level not in VOLUME_VALUES:
            raise ValueError("volume needs a known level")
        return [
            MidiCCEvent(
                CC["relative_volume"],
                VOLUME_VALUES[action.level],
                settings.channel,
                action.level.replace("_", " "),
            )
        ]
    if action.name == "go_to_bar":
        if action.bar is None:
            raise ValueError("go_to_bar needs a bar")
        return [_locate(action.bar, bpm, settings, f"go to bar {action.bar}")]
    if action.name == "go_to_marker":
        if action.index is None:
            raise ValueError("go_to_marker needs an index")
        number = marker_cc(action.index)
        return [MidiCCEvent(number, 127, settings.channel, f"go to marker {action.index}")]
    if action.name == "undo":
        return [KeystrokeEvent(undo_script(), "undo")]
    if action.name == "cycle_on":
        if memory.cycle_on:
            return []
        return [_cc("cycle", settings, "cycle on")]
    if action.name == "cycle_off":
        if not memory.cycle_on:
            return []
        return [_cc("cycle", settings, "cycle off")]
    if action.name == "loop_range":
        if action.start_bar is None or action.end_bar is None:
            raise ValueError("loop_range needs both bars")
        return _locator_macro(action.start_bar, action.end_bar, memory, bpm, settings)
    if action.name == "loop_bars":
        start, end = loop_bars_bounds(action, memory)
        return _locator_macro(start, end, memory, bpm, settings)
    if action.name == "redo_take":
        return _redo_steps(memory, bpm, settings)
    if action.name in {"sleep", "wake_up"}:
        return []
    raise ValueError(f"no Logic plan for {action.name}")


def _redo_steps(memory: TransportMemory, bpm: float, settings: CompileSettings) -> list[Event]:
    steps: list[Event] = [_cc("stop", settings, "stop")]
    if settings.redo_discard_mode == "discard_cc":
        steps.append(_cc("discard_recording", settings, "discard recording"))
    elif settings.redo_discard_mode == "undo":
        steps.append(KeystrokeEvent(undo_script(), "undo"))
    else:
        raise ValueError("redo discard_mode must be discard_cc or undo")
    plan = choose_rewind(memory, settings.redo_rewind)
    if plan.kind == "bar" and plan.bar is not None:
        steps.append(_locate(plan.bar, bpm, settings, f"return to bar {plan.bar}"))
    else:
        steps.append(_cc("go_to_beginning", settings, "go to beginning"))
    steps.append(_cc("record", settings, "record"))
    return steps


def _locator_macro(
    start: int,
    end: int,
    memory: TransportMemory,
    bpm: float,
    settings: CompileSettings,
) -> list[Event]:
    steps: list[Event] = [
        _locate(start, bpm, settings, f"locate bar {start}"),
        _cc("left_locator", settings, "left locator"),
        _locate(end, bpm, settings, f"locate bar {end}"),
        _cc("right_locator", settings, "right locator"),
    ]
    if not memory.cycle_on:
        steps.append(_cc("cycle", settings, "cycle"))
    steps.append(_locate(start, bpm, settings, f"return to bar {start}"))
    return steps


def _cc(name: str, settings: CompileSettings, label: str) -> MidiCCEvent:
    return MidiCCEvent(CC[name], 127, settings.channel, label)


def _locate(bar: int, bpm: float, settings: CompileSettings, label: str) -> MidiSysExEvent:
    data = locate_bar_sysex(
        bar,
        bpm=bpm,
        beats_per_bar=settings.beats_per_bar,
        fps=settings.fps,
        offset_hours=settings.smpte_offset_hours,
        device_id=settings.mmc_device_id,
    )
    return MidiSysExEvent(data, label)

"""Transport memory: where the last punch was, and whether cycle is on.

Logic Voice only knows what it sent. Toggle cycle in Logic with the mouse and
the next spoken "cycle" resyncs this memory. "loop on" sends the cycle CC only
when this memory says cycle is off, so a second "loop on" cannot turn it off.
"""

from __future__ import annotations

from dataclasses import dataclass

from logic_voice.actions import Action


@dataclass
class TransportMemory:
    current_bar: int | None = None
    last_punch_bar: int | None = None
    cycle_on: bool = False
    cycle_start_bar: int | None = None
    cycle_end_bar: int | None = None
    recording: bool = False


@dataclass(frozen=True)
class Rewind:
    kind: str
    bar: int | None = None


def choose_rewind(memory: TransportMemory, mode: str) -> Rewind:
    """Pick the locate target for a one-phrase redo.

    auto: cycle start when a cycle is on, else the last punch bar, else the top.
    """
    if mode == "beginning":
        return Rewind("beginning")
    if mode == "cycle_start":
        if memory.cycle_start_bar:
            return Rewind("bar", memory.cycle_start_bar)
        return Rewind("beginning")
    if mode == "last_punch":
        if memory.last_punch_bar:
            return Rewind("bar", memory.last_punch_bar)
        return Rewind("beginning")
    if mode == "auto":
        if memory.cycle_on and memory.cycle_start_bar:
            return Rewind("bar", memory.cycle_start_bar)
        if memory.last_punch_bar:
            return Rewind("bar", memory.last_punch_bar)
        return Rewind("beginning")
    raise ValueError("rewind mode must be auto, last_punch, cycle_start, or beginning")


def loop_bars_bounds(action: Action, memory: TransportMemory) -> tuple[int, int]:
    if action.bars is None:
        raise ValueError("loop_bars needs a bar count")
    start = action.start_bar if action.start_bar is not None else (memory.current_bar or 1)
    return start, start + action.bars


def _set_recording(memory: TransportMemory, session: object | None, recording: bool) -> None:
    memory.recording = recording
    if session is not None:
        session.recording = recording  # type: ignore[attr-defined]


def remember(memory: TransportMemory, session: object | None, action: Action, rewind_mode: str) -> None:
    name = action.name
    if name == "go_to_bar" and action.bar is not None:
        memory.current_bar = action.bar
    elif name == "go_to_beginning":
        memory.current_bar = 1
    elif name == "record":
        _set_recording(memory, session, True)
        memory.last_punch_bar = memory.current_bar
    elif name in {"stop", "discard_recording"}:
        _set_recording(memory, session, False)
    elif name == "redo_take":
        plan = choose_rewind(memory, rewind_mode)
        if plan.kind == "bar" and plan.bar is not None:
            memory.current_bar = plan.bar
            memory.last_punch_bar = plan.bar
        else:
            memory.current_bar = 1
            memory.last_punch_bar = 1
        _set_recording(memory, session, True)
    elif name == "loop_range":
        memory.cycle_on = True
        memory.cycle_start_bar = action.start_bar
        memory.cycle_end_bar = action.end_bar
        memory.current_bar = action.start_bar
    elif name == "loop_bars":
        start, end = loop_bars_bounds(action, memory)
        memory.cycle_on = True
        memory.cycle_start_bar = start
        memory.cycle_end_bar = end
        memory.current_bar = start
    elif name == "cycle":
        memory.cycle_on = not memory.cycle_on
    elif name == "cycle_on":
        memory.cycle_on = True
    elif name == "cycle_off":
        memory.cycle_on = False
    elif name == "sleep" and session is not None:
        session.asleep = True  # type: ignore[attr-defined]
        session.armed_until = 0.0  # type: ignore[attr-defined]
    elif name == "wake_up" and session is not None:
        session.asleep = False  # type: ignore[attr-defined]

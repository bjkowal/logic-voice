"""MIDI port open/close. mido is imported only when a port is actually opened.

Port names are matched exactly. An IAC Bus 1 alias is accepted only when the
requested name is the IAC bus, so a missing port can never fall through to the
MOTU or another hardware interface.
"""

from __future__ import annotations

import logging
import re

from logic_voice.errors import MIDIPortError

_BUS1 = re.compile(r"\bbus 1\b", re.IGNORECASE)
LOG = logging.getLogger("logic_voice")


def is_iac_bus1(name: str) -> bool:
    return "iac" in name.lower() and _BUS1.search(name) is not None


def resolve_port(available: list[str], wanted: str) -> str:
    for name in available:
        if name == wanted or name.lower() == wanted.lower():
            return name
    wanted_folded = wanted.strip().lower()
    alias = wanted_folded in {"auto", "iac", "iac driver bus 1"} or (
        "iac" in wanted_folded and _BUS1.search(wanted) is not None
    )
    if alias:
        matches = [name for name in available if is_iac_bus1(name)]
        if len(matches) == 1:
            return matches[0]
        raise MIDIPortError(
            "IAC Bus 1 is not a single available port. "
            f"Refusing to guess a hardware port. Available: {available}"
        )
    raise MIDIPortError(
        f"MIDI port {wanted!r} is not available. "
        f"Refusing to guess a hardware port. Available: {available}"
    )


def list_midi_ports() -> tuple[list[str], list[str]]:
    import mido

    return list(mido.get_input_names()), list(mido.get_output_names())


def to_mido_message(data: bytes):
    import mido

    if not data:
        raise MIDIPortError("empty MIDI message")
    if data[0] == 0xF0:
        if data[-1] != 0xF7:
            raise MIDIPortError("SysEx must end with F7")
        return mido.Message("sysex", data=tuple(data[1:-1]))
    if (data[0] & 0xF0) == 0xB0 and len(data) >= 3:
        return mido.Message(
            "control_change",
            channel=data[0] & 0x0F,
            control=data[1],
            value=data[2],
        )
    raise MIDIPortError("Logic Voice sends controller messages and MMC SysEx only")


class MidiOutput:
    def __init__(self, name: str) -> None:
        self.name = name
        self._port = None

    def open(self) -> str:
        import mido

        resolved = resolve_port(list(mido.get_output_names()), self.name)
        self._port = mido.open_output(resolved)
        self.name = resolved
        return resolved

    def send(self, data: bytes) -> None:
        if self._port is None:
            raise MIDIPortError("MIDI output is not open")
        self._port.send(to_mido_message(data))

    def close(self) -> None:
        if self._port is not None:
            self._port.close()
            self._port = None


class MidiInput:
    def __init__(self, name: str, on_bytes) -> None:
        self.name = name
        self.on_bytes = on_bytes
        self._port = None

    def open(self) -> str:
        import mido

        resolved = resolve_port(list(mido.get_input_names()), self.name)
        self._port = mido.open_input(resolved, callback=self._callback)
        self.name = resolved
        return resolved

    def _callback(self, message) -> None:
        try:
            self.on_bytes(bytes(message.bytes()))
        except Exception:
            LOG.exception("MIDI input was ignored after an error")

    def close(self) -> None:
        if self._port is not None:
            self._port.close()
            self._port = None

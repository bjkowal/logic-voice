"""MIDI foot-pedal trigger and short-message decoder.

The decoder understands complete status bytes (what mido delivers). It does
not record a stream. A press toggles listening; a release does not.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PedalConfig:
    type: str
    number: int
    channel: int | None = None

    def describe(self) -> str:
        where = "any channel" if self.channel is None else f"channel {self.channel}"
        kind = "CC" if self.type == "cc" else "note"
        return f"{kind} {self.number} ({where})"


@dataclass(frozen=True)
class MidiMessage:
    kind: str
    channel: int | None = None
    number: int | None = None
    value: int | None = None


def decode_midi_bytes(data: bytes) -> MidiMessage:
    if not data:
        return MidiMessage("other")
    status = data[0]
    if status == 0xF8:
        return MidiMessage("clock")
    if status == 0xFC:
        return MidiMessage("stop")
    if status == 0xFA:
        return MidiMessage("start")
    if status >= 0xF0:
        return MidiMessage("system")
    channel = (status & 0x0F) + 1
    kind = status & 0xF0
    if kind == 0xB0 and len(data) >= 3:
        return MidiMessage("cc", channel, data[1], data[2])
    if kind == 0x90 and len(data) >= 3:
        if data[2] == 0:
            return MidiMessage("note_off", channel, data[1], 0)
        return MidiMessage("note_on", channel, data[1], data[2])
    if kind == 0x80 and len(data) >= 3:
        return MidiMessage("note_off", channel, data[1], data[2])
    return MidiMessage("other", channel)


def is_pedal_press(message: MidiMessage, config: PedalConfig) -> bool:
    if config.channel is not None and message.channel != config.channel:
        return False
    if config.type == "cc":
        return message.kind == "cc" and message.number == config.number and (message.value or 0) > 0
    if config.type == "note":
        return message.kind == "note_on" and message.number == config.number
    raise ValueError("pedal type must be cc or note")


class PedalDecoder:
    def __init__(self, config: PedalConfig, debounce_s: float = 0.3) -> None:
        self.config = config
        self.debounce_s = debounce_s
        self.last_at = float("-inf")

    def feed(self, message: MidiMessage, now: float) -> bool:
        if not is_pedal_press(message, self.config):
            return False
        if now - self.last_at < self.debounce_s:
            return False
        self.last_at = now
        return True


def learn_pedal(message: MidiMessage) -> PedalConfig | None:
    """The next press becomes the toggle. Releases are ignored."""
    if message.kind == "cc" and message.number is not None and (message.value or 0) > 0:
        return PedalConfig("cc", message.number, message.channel)
    if message.kind == "note_on" and message.number is not None:
        return PedalConfig("note", message.number, message.channel)
    return None

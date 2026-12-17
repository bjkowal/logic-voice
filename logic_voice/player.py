"""Send compiled events. The sleep and MIDI callbacks are injected."""

from __future__ import annotations

from collections.abc import Callable

from logic_voice.compile import DelayEvent, KeystrokeEvent, MidiCCEvent, MidiSysExEvent


class EventPlayer:
    def __init__(
        self,
        send_midi: Callable[[bytes], None],
        run_script: Callable[[str], str],
        sleep: Callable[[float], None],
    ) -> None:
        self.send_midi = send_midi
        self.run_script = run_script
        self.sleep = sleep

    def play(self, events: list | tuple) -> list[str]:
        notes: list[str] = []
        for event in events:
            if isinstance(event, DelayEvent):
                if event.seconds > 0:
                    self.sleep(event.seconds)
            elif isinstance(event, MidiCCEvent):
                self.send_midi(event.to_bytes())
            elif isinstance(event, MidiSysExEvent):
                self.send_midi(event.data)
            elif isinstance(event, KeystrokeEvent):
                result = self.run_script(event.script)
                if (result or "").strip() == "not_frontmost":
                    notes.append("Logic Pro was not the front app, so the key was not sent")
            else:
                raise TypeError(f"unknown event {type(event).__name__}")
        return notes

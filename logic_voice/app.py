"""Process wiring: MIDI, microphone, hotkey, and the chosen UI.

The microphone stream is opened only while listening is on, and closed again
when listening is turned off. Dry-run never opens a port or the microphone.
"""

from __future__ import annotations

import sys
import time

from logic_voice.applescript import run_osascript
from logic_voice.cli_ui import run_cli
from logic_voice.compile import MidiCCEvent
from logic_voice.config import AppConfig
from logic_voice.engine import Engine
from logic_voice.errors import AudioUnavailable, MenuBarUnavailable
from logic_voice.grammar import build_phrases, grammar_json
from logic_voice.hotkey import start_hotkey_listener
from logic_voice.learn import LearnStep, LearnWizard, run_learn_wizard
from logic_voice.listen import AudioListener, build_gate, list_input_devices
from logic_voice.menubar import run_menubar
from logic_voice.midi_io import MidiInput, MidiOutput
from logic_voice.panel import run_panel
from logic_voice.player import EventPlayer
from logic_voice.status_text import format_result


class Application:
    def __init__(self, config: AppConfig, *, dry_run: bool = False, ui: str | None = None) -> None:
        self.config = config
        self.dry_run = dry_run
        self.ui = ui or config.ui
        self.engine = Engine(config)
        self.output: MidiOutput | None = None
        self.inputs: list[MidiInput] = []
        self.listener: AudioListener | None = None
        self.wizard = LearnWizard()
        self._hotkey = None
        self._prepared = False
        self._closed = False

    def prepare(self) -> None:
        if self._prepared:
            return
        self._prepared = True
        self.engine.player = EventPlayer(self._send_midi, self._run_script, time.sleep)
        if self.dry_run:
            print("Dry run: microphone and MIDI ports stay closed. Events are printed.")
            self._start_hotkey()
            return
        self._open_output()
        self._open_inputs()
        self._start_hotkey()
        if self.engine.session.listening:
            self._sync_mic()

    def run(self) -> None:
        self.prepare()
        try:
            self._run_ui()
        finally:
            self.shutdown()

    def toggle(self, source: str) -> bool:
        self.prepare()
        enabled = self.engine.toggle_listening(source)
        self._sync_mic()
        print("Listening ON" if enabled else "Listening OFF")
        return enabled

    def set_input_device(self, device: str | int) -> None:
        self.engine.input_device = device
        print(f"Input device: {device}")
        if self.engine.mic_open:
            self._close_mic()
            self._open_mic()

    def select_mic(self, text: str) -> None:
        if text.isdigit():
            self.set_input_device(int(text))
            return
        try:
            devices = list_input_devices()
        except AudioUnavailable as exc:
            print(exc)
            return
        for device in devices:
            if text.lower() in str(device["name"]).lower():
                self.set_input_device(int(device["index"]))
                return
        print("No input matched. Type mics to list them.")

    def run_learn(self, *, shutdown_after: bool = True) -> None:
        self.prepare()
        try:
            run_learn_wizard(self._send_learn_step, channel=self.config.midi.channel)
        finally:
            if shutdown_after:
                self.shutdown()

    def send_next_learn(self) -> LearnStep | None:
        self.prepare()
        step = self.wizard.current
        if step is None:
            return None
        self._send_learn_step(step)
        self.wizard.advance()
        return step

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._close_mic()
        for port in self.inputs:
            try:
                port.close()
            except Exception:
                pass
        if self.output is not None:
            try:
                self.output.close()
            except Exception:
                pass
        if self._hotkey is not None:
            try:
                self._hotkey.stop()
            except Exception:
                pass

    def _run_ui(self) -> None:
        choice = self.ui
        if choice == "auto":
            choice = "menu" if sys.platform == "darwin" else "cli"
        if choice == "menu":
            try:
                run_menubar(self)
                return
            except MenuBarUnavailable as exc:
                print(exc)
        if choice == "tk":
            try:
                run_panel(self)
                return
            except ImportError as exc:
                print(f"The window could not be opened ({exc}). Using the terminal.")
            except Exception as exc:
                if exc.__class__.__name__ == "TclError":
                    print(f"The window could not be opened ({exc}). Using the terminal.")
                else:
                    raise
        run_cli(self)

    def _send_learn_step(self, step: LearnStep) -> None:
        if self.engine.player is None:
            self.prepare()
        event = MidiCCEvent(step.cc, step.value, self.config.midi.channel, step.label)
        assert self.engine.player is not None
        self.engine.player.play([event])
        print(f"Sent {step.label}: CC {step.cc} value {step.value} channel {self.config.midi.channel}")

    def _send_midi(self, data: bytes) -> None:
        if self.dry_run or self.output is None:
            print(f"MIDI {data.hex(' ')}")
            return
        self.output.send(data)

    def _run_script(self, script: str) -> str:
        if self.dry_run or sys.platform != "darwin":
            if 'keystroke "z"' in script:
                print("Undo keystroke is ready for Logic Pro (Command+Z). Not sent from this machine.")
            return ""
        return run_osascript(script)

    def _open_output(self) -> None:
        self.output = MidiOutput(self.config.midi.out_port)
        try:
            resolved = self.output.open()
        except Exception as exc:
            print(f"MIDI output not opened ({exc}). Commands will be printed instead of sent.")
            self.output = None
            return
        print(f"MIDI out: {resolved} channel {self.config.midi.channel}")

    def _open_inputs(self) -> None:
        names: list[str] = []
        if self.config.midi.clock_port:
            names.append(self.config.midi.clock_port)
        if self.config.pedal.enabled and self.config.pedal.port:
            names.append(self.config.pedal.port)
        seen: set[str] = set()
        for name in names:
            if name in seen:
                continue
            port = MidiInput(name, self.engine.feed_midi)
            try:
                resolved = port.open()
            except Exception as exc:
                print(f"MIDI input {name!r} not opened ({exc}).")
                continue
            seen.add(name)
            seen.add(resolved)
            self.inputs.append(port)
            print(f"MIDI in: {resolved}")

    def _start_hotkey(self) -> None:
        if not self.config.hotkey:
            return
        self._hotkey = start_hotkey_listener(self.config.hotkey, lambda: self.toggle("hotkey"))

    def _sync_mic(self) -> None:
        if self.dry_run:
            self.engine.set_mic_open(False)
            return
        if self.engine.session.listening:
            self._open_mic()
        else:
            self._close_mic()

    def _open_mic(self) -> None:
        if self.listener is not None:
            self.engine.set_mic_open(True)
            return
        phrases = build_phrases(
            self.config.wake.words,
            max_bar=self.config.vosk.max_bar,
            loop_max=self.config.vosk.loop_max,
            word_limit=self.config.vosk.word_limit,
        )
        listener = AudioListener(
            model_path=self.config.vosk.model_path,
            grammar=grammar_json(phrases),
            device=self.engine.input_device,
            sample_rate=self.config.audio.sample_rate,
            gate=build_gate(
                self.config.audio.vad,
                self.config.audio.rms_threshold,
                self.config.audio.sample_rate,
            ),
            on_text=self._on_transcript,
        )
        try:
            listener.start()
        except AudioUnavailable as exc:
            print(exc)
            self.engine.set_listening(False, "audio")
            self.engine.set_mic_open(False)
            return
        self.listener = listener
        self.engine.set_mic_open(True)
        print("Microphone open. Listening for commands.")

    def _close_mic(self) -> None:
        listener = self.listener
        self.listener = None
        if listener is not None:
            listener.stop()
            print("Microphone closed.")
        self.engine.set_mic_open(False)

    def _on_transcript(self, text: str) -> None:
        result = self.engine.handle_transcript(text)
        print(format_result(result.status, self.engine.last_action, result.events))

"""Turn transcripts into Logic events. This module does not open devices."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from logic_voice.actions import RECORDING_GUARD_ACTIONS, Action
from logic_voice.ai_brain import AIBrain
from logic_voice.compile import CompileSettings, Event, compile_actions
from logic_voice.config import AppConfig
from logic_voice.errors import AIDisabled, AITransportError, ValidationError
from logic_voice.pedal import PedalConfig, PedalDecoder, decode_midi_bytes, learn_pedal
from logic_voice.player import EventPlayer
from logic_voice.session import Interpretation, ListeningSwitch, VoiceSession
from logic_voice.tempo import TempoTracker
from logic_voice.transport import TransportMemory, remember

LOG = logging.getLogger("logic_voice")


@dataclass(frozen=True)
class HandleResult:
    status: str
    actions: tuple[Action, ...]
    events: tuple[Event, ...]
    transcript: str
    detail: str = ""
    source: str = "offline"


class Engine:
    def __init__(
        self,
        config: AppConfig,
        *,
        ai: AIBrain | None = None,
        player: EventPlayer | None = None,
        clock=time.monotonic,
    ) -> None:
        self.config = config
        self.session = VoiceSession(
            wake_enabled=config.wake.enabled,
            wake_words=config.wake.words,
            stop_words=config.wake.stop_words,
            armed_window_s=config.wake.armed_window_s,
            cooldown_s=config.debounce_s,
            recording_guard=config.recording_guard,
            listening_switch=ListeningSwitch(config.listening_on_launch, "launch"),
        )
        self.memory = TransportMemory(cycle_on=config.midi.assume_cycle_on)
        self.tempo = TempoTracker(config.midi.fallback_bpm)
        self.ai = ai if ai is not None else AIBrain(
            enabled=config.ai.enabled,
            provider=config.ai.provider,
            base_url=config.ai.base_url,
            model=config.ai.model,
            api_key_env=config.ai.api_key_env,
            timeout_s=config.ai.timeout_s,
        )
        self.player = player
        self.clock = clock
        self.input_device = config.audio.input_device
        self.mic_open = False
        self.last_transcript = ""
        self.last_action = ""
        self.last_status = ""
        self.pedal_enabled = config.pedal.enabled
        self.pedal_learning = False
        self.pedal = PedalDecoder(
            PedalConfig(config.pedal.type, config.pedal.number, config.pedal.channel),
            config.pedal.debounce_s,
        )
        self._lock = threading.Lock()

    def toggle_listening(self, source: str) -> bool:
        with self._lock:
            return self.session.toggle_listening(source)

    def set_listening(self, on: bool, source: str) -> bool:
        with self._lock:
            return self.session.set_listening(on, source)

    def toggle_wake(self) -> bool:
        with self._lock:
            self.session.wake_enabled = not self.session.wake_enabled
            return self.session.wake_enabled

    def toggle_guard(self) -> bool:
        with self._lock:
            self.session.recording_guard = not self.session.recording_guard
            return self.session.recording_guard

    def set_mic_open(self, open_: bool) -> None:
        with self._lock:
            self.mic_open = open_

    def begin_pedal_learn(self) -> None:
        with self._lock:
            self.pedal_learning = True

    def handle_transcript(self, text: str, now: float | None = None) -> HandleResult:
        moment = self.clock() if now is None else now
        with self._lock:
            return self._handle_locked(text, moment)

    def feed_midi(self, data: bytes, now: float | None = None) -> str | None:
        message = decode_midi_bytes(data)
        moment = self.clock() if now is None else now
        if message.kind == "clock":
            self.tempo.observe_clock(moment)
            return None
        if message.kind == "stop":
            self.tempo.reset_clock_gap()
            return None
        with self._lock:
            if self.pedal_learning:
                learned = learn_pedal(message)
                if learned is None:
                    return None
                self.pedal = PedalDecoder(learned, self.config.pedal.debounce_s)
                self.pedal_enabled = True
                self.pedal_learning = False
                return "pedal_learned"
            should_toggle = self.pedal_enabled and self.pedal.feed(message, moment)
        if should_toggle:
            self.toggle_listening("midi_pedal")
            return "toggled"
        return None

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "listening": self.session.listening,
                "recording": self.session.recording,
                "wake": self.session.wake_enabled,
                "guard": self.session.recording_guard,
                "asleep": self.session.asleep,
                "transcript": self.last_transcript,
                "action": self.last_action,
                "status": self.last_status,
                "mic_open": self.mic_open,
                "bpm": self.tempo.current_bpm(),
                "device": self.input_device,
                "ai": self.ai.enabled,
                "pedal": self.pedal.config.describe() if self.pedal_enabled else "off",
                "toggle_source": self.session.last_toggle_source,
            }

    def _handle_locked(self, text: str, now: float) -> HandleResult:
        interp = self.session.interpret(text, now)
        self.last_transcript = interp.transcript or text
        status, actions, detail, source = self._maybe_ai(interp, now)
        if status != "command":
            self.last_status = status
            return HandleResult(status, (), (), self.last_transcript, detail, source)
        settings = self._settings()
        try:
            events = compile_actions(
                actions,
                memory=self.memory,
                bpm=self.tempo.current_bpm(),
                settings=settings,
            )
        except ValueError as exc:
            self.last_status = "rejected"
            return HandleResult("rejected", (), (), self.last_transcript, str(exc), source)
        notes: list[str] = []
        if self.player is not None and events:
            try:
                notes = self.player.play(events)
            except Exception as exc:
                LOG.error("Command was not sent: %s", exc)
                self.last_status = "send_error"
                self.last_action = ", ".join(action.describe() for action in actions) + " (send failed)"
                return HandleResult(
                    "send_error",
                    tuple(actions),
                    tuple(events),
                    self.last_transcript,
                    "send failed",
                    source,
                )
        for action in actions:
            remember(self.memory, self.session, action, settings.redo_rewind)
        self.last_status = "command"
        self.last_action = ", ".join(action.describe() for action in actions)
        if notes:
            self.last_action = f"{self.last_action} ({'; '.join(notes)})"
        if source == "offline":
            LOG.info("heard %r -> %s", self.last_transcript, self.last_action)
        else:
            LOG.info("AI plan -> %s", self.last_action)
        return HandleResult(
            "command",
            tuple(actions),
            tuple(events),
            self.last_transcript,
            detail,
            source,
        )

    def _maybe_ai(
        self,
        interp: Interpretation,
        now: float,
    ) -> tuple[str, tuple[Action, ...], str, str]:
        if interp.status != "unrecognized" or not self.ai.enabled:
            return interp.status, interp.actions, interp.detail, "offline"
        phrase = interp.phrase or interp.transcript
        try:
            actions = self.ai.interpret(phrase)
        except AIDisabled:
            return "unrecognized", (), "AI brain is off", "offline"
        except (ValidationError, AITransportError) as exc:
            return "ai_rejected", (), str(exc), "ai"
        if not actions:
            return "unrecognized", (), "AI returned no actions", "ai"
        if self.session.recording and self.session.recording_guard:
            if any(action.name not in RECORDING_GUARD_ACTIONS for action in actions):
                return "ignored_recording_guard", (), "AI plan blocked while recording", "ai"
        if not self.session.accept_actions(actions, now):
            return "ignored_debounce", (), "AI plan debounced", "ai"
        if self.session.wake_enabled:
            self.session.arm(now)
        return "command", actions, "", "ai"

    def _settings(self) -> CompileSettings:
        midi = self.config.midi
        redo = self.config.redo
        return CompileSettings(
            channel=midi.channel,
            beats_per_bar=midi.beats_per_bar,
            fps=midi.fps,
            smpte_offset_hours=midi.smpte_offset_hours,
            mmc_device_id=midi.mmc_device_id,
            event_gap_s=midi.event_gap_s,
            redo_event_gap_s=redo.event_gap_s,
            redo_discard_mode=redo.discard_mode,
            redo_rewind=redo.rewind,
        )

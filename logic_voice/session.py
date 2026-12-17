"""Listening, wake-word, debounce, and recording-guard state.

Menu bar, global hotkey, and MIDI pedal all flip the same listening switch.
Voice transcripts are ignored while that switch is off.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from logic_voice.actions import DEBOUNCE_BYPASS, RECORDING_GUARD_ACTIONS, Action
from logic_voice.commands import parse_phrase, strip_wake
from logic_voice.textutil import normalize_transcript


@dataclass(frozen=True)
class Interpretation:
    status: str
    actions: tuple[Action, ...]
    transcript: str
    phrase: str
    detail: str = ""


@dataclass
class ListeningSwitch:
    """One on/off flag shared by every physical toggle."""

    on: bool = False
    source: str = "init"

    def set(self, on: bool, source: str) -> bool:
        self.on = bool(on)
        self.source = source
        return self.on

    def toggle(self, source: str) -> bool:
        return self.set(not self.on, source)


@dataclass
class VoiceSession:
    wake_enabled: bool = True
    wake_words: tuple[str, ...] = ("hey logic", "computer")
    stop_words: tuple[str, ...] = ("stop",)
    armed_window_s: float = 6.0
    cooldown_s: float = 0.45
    recording_guard: bool = True
    listening_switch: ListeningSwitch = field(default_factory=ListeningSwitch)
    asleep: bool = False
    armed_until: float = 0.0
    recording: bool = False
    last_accept_at: float | None = None
    last_by_action: dict[str, float] = field(default_factory=dict)

    @property
    def listening(self) -> bool:
        return self.listening_switch.on

    @property
    def last_toggle_source(self) -> str:
        return self.listening_switch.source

    def set_listening(self, on: bool, source: str) -> bool:
        state = self.listening_switch.set(on, source)
        if not state:
            self.armed_until = 0.0
        return state

    def toggle_listening(self, source: str) -> bool:
        return self.set_listening(not self.listening, source)

    def arm(self, now: float) -> None:
        self.armed_until = now + self.armed_window_s

    def interpret(self, text: str, now: float) -> Interpretation:
        if not self.listening:
            return Interpretation("ignored_not_listening", (), text, "")
        normalized = normalize_transcript(text)
        if not normalized or "[unk]" in normalized.split():
            return Interpretation("ignored_unk", (), normalized, "")
        if self.asleep:
            return self._while_asleep(normalized, now)
        stripped, had_wake = strip_wake(normalized, self.wake_words)
        permission, phrase = self._permission(normalized, stripped, had_wake, now)
        if permission == "arm":
            self.arm(now)
            return Interpretation("armed", (), normalized, "")
        if permission == "deny":
            return Interpretation("ignored_wake", (), normalized, phrase)
        action = parse_phrase(phrase)
        if action is None:
            if self._guard_active():
                return Interpretation(
                    "ignored_recording_guard",
                    (),
                    normalized,
                    phrase,
                    "unrecognized while recording",
                )
            return Interpretation("unrecognized", (), normalized, phrase)
        if self._guard_active() and action.name not in RECORDING_GUARD_ACTIONS:
            return Interpretation(
                "ignored_recording_guard",
                (),
                normalized,
                phrase,
                action.name,
            )
        if action.name == "sleep":
            self.asleep = True
            self.armed_until = 0.0
            return Interpretation("sleep", (), normalized, phrase)
        if action.name == "wake_up":
            self.asleep = False
            self.arm(now)
            return Interpretation("wake", (), normalized, phrase)
        if not self._debounce_ok(action, now):
            return Interpretation("ignored_debounce", (), normalized, phrase, action.name)
        self._stamp((action,), now)
        if self.wake_enabled:
            self.arm(now)
        return Interpretation("command", (action,), normalized, phrase)

    def accept_actions(self, actions: tuple[Action, ...], now: float) -> bool:
        """Debounce a plan that did not come from the offline parser (the AI brain)."""
        if not actions:
            return False
        if any(action.name in DEBOUNCE_BYPASS for action in actions):
            self._stamp(actions, now)
            return True
        for action in actions:
            last = self.last_by_action.get(action.debounce_key())
            if last is not None and (now - last) < self.cooldown_s:
                return False
        self._stamp(actions, now)
        return True

    def _while_asleep(self, normalized: str, now: float) -> Interpretation:
        stripped, had_wake = strip_wake(normalized, self.wake_words)
        if stripped == "wake up" or (had_wake and stripped == ""):
            self.asleep = False
            self.arm(now)
            return Interpretation("wake", (), normalized, stripped)
        return Interpretation("ignored_asleep", (), normalized, stripped)

    def _permission(
        self,
        normalized: str,
        stripped: str,
        had_wake: bool,
        now: float,
    ) -> tuple[str, str]:
        if not self.wake_enabled:
            return "ok", stripped if had_wake else normalized
        if had_wake and stripped == "":
            return "arm", ""
        if had_wake or now < self.armed_until:
            return "ok", stripped if had_wake else normalized
        if normalized in self.stop_words:
            return "ok", normalized
        # One-phrase abort / redo while a take is rolling.
        if self._guard_active():
            action = parse_phrase(normalized)
            if action is not None and action.name in RECORDING_GUARD_ACTIONS:
                return "ok", normalized
        return "deny", normalized

    def _guard_active(self) -> bool:
        return self.recording and self.recording_guard

    def _debounce_ok(self, action: Action, now: float) -> bool:
        if action.name in DEBOUNCE_BYPASS:
            return True
        last = self.last_by_action.get(action.debounce_key())
        if last is None:
            return True
        return (now - last) >= self.cooldown_s

    def _stamp(self, actions: tuple[Action, ...], now: float) -> None:
        self.last_accept_at = now
        for action in actions:
            self.last_by_action[action.debounce_key()] = now

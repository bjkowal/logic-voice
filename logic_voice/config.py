"""JSON config. Missing keys use defaults. Unknown keys are an error.

The API key itself is never stored here. ``api_key_env`` names the variable
to read later, only if the AI brain is enabled.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from logic_voice.errors import ConfigError
from logic_voice.hotkey import parse_hotkey
from logic_voice.textutil import normalize_transcript


@dataclass(frozen=True)
class AudioSettings:
    input_device: str | int | None = None
    sample_rate: int = 16000
    rms_threshold: float = 0.015
    vad: str = "energy"


@dataclass(frozen=True)
class VoskSettings:
    model_path: str = "models/vosk-model-small-en-us-0.15"
    max_bar: int = 64
    loop_max: int = 32
    word_limit: int = 20


@dataclass(frozen=True)
class WakeSettings:
    enabled: bool = True
    words: tuple[str, ...] = ("hey logic", "computer")
    armed_window_s: float = 6.0
    stop_words: tuple[str, ...] = ("stop",)


@dataclass(frozen=True)
class PedalSettings:
    enabled: bool = False
    port: str | None = None
    type: str = "cc"
    number: int = 64
    channel: int | None = None
    debounce_s: float = 0.3


@dataclass(frozen=True)
class MidiSettings:
    out_port: str = "IAC Driver Bus 1"
    clock_port: str = "IAC Driver Bus 1"
    channel: int = 16
    fallback_bpm: float = 120.0
    beats_per_bar: int = 4
    fps: int = 25
    smpte_offset_hours: int = 1
    mmc_device_id: int = 127
    event_gap_s: float = 0.15
    assume_cycle_on: bool = False


@dataclass(frozen=True)
class RedoSettings:
    discard_mode: str = "discard_cc"
    rewind: str = "auto"
    event_gap_s: float = 0.15


@dataclass(frozen=True)
class AISettings:
    enabled: bool = False
    provider: str = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    model: str = "llama3.2"
    api_key_env: str = "LOGIC_VOICE_AI_API_KEY"
    timeout_s: float = 30.0


@dataclass(frozen=True)
class AppConfig:
    audio: AudioSettings
    vosk: VoskSettings
    wake: WakeSettings
    debounce_s: float
    recording_guard: bool
    listening_on_launch: bool
    hotkey: str
    pedal: PedalSettings
    midi: MidiSettings
    redo: RedoSettings
    ai: AISettings
    ui: str = "auto"
    log_level: str = "INFO"

    @classmethod
    def defaults(cls, env: Mapping[str, str] | None = None) -> AppConfig:
        return cls._from_dict({}, {} if env is None else env)

    @classmethod
    def load(cls, path: Path, env: Mapping[str, str] | None = None) -> AppConfig:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ConfigError(f"Could not read {path}") from exc
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError("config root must be a JSON object")
        return cls._from_dict(raw, os.environ if env is None else env)

    @classmethod
    def _from_dict(cls, raw: dict, env: Mapping[str, str]) -> AppConfig:
        _keys(
            raw,
            {
                "audio",
                "vosk",
                "wake",
                "debounce_s",
                "recording_guard",
                "listening_on_launch",
                "hotkey",
                "pedal",
                "midi",
                "redo",
                "ai",
                "ui",
                "log_level",
            },
            "config",
        )
        audio = _audio(raw.get("audio", {}))
        vosk = _vosk(raw.get("vosk", {}))
        wake = _wake(raw.get("wake", {}))
        pedal = _pedal(raw.get("pedal", {}))
        midi = _midi(raw.get("midi", {}))
        redo = _redo(raw.get("redo", {}))
        ai = _ai(raw.get("ai", {}))
        debounce_s = _float(raw, "debounce_s", 0.45, 0.0, 5.0)
        recording_guard = _bool(raw, "recording_guard", True)
        listening_on_launch = _bool(raw, "listening_on_launch", False)
        hotkey = _str(raw, "hotkey", "ctrl+alt+l")
        if hotkey:
            try:
                parse_hotkey(hotkey)
            except ValueError as exc:
                raise ConfigError(f"hotkey: {exc}") from exc
        ui = _choice(raw, "ui", "auto", {"auto", "cli", "tk", "menu"})
        log_level = _choice(
            raw,
            "log_level",
            "INFO",
            {"DEBUG", "INFO", "WARNING", "ERROR"},
        )
        forced = _env_flag(env, "LOGIC_VOICE_AI")
        if forced is not None:
            ai = AISettings(
                enabled=forced,
                provider=_env_choice(env, "LOGIC_VOICE_AI_PROVIDER", ai.provider, {"ollama", "openai", "anthropic"}),
                base_url=env.get("LOGIC_VOICE_AI_BASE_URL", ai.base_url),
                model=env.get("LOGIC_VOICE_AI_MODEL", ai.model),
                api_key_env=ai.api_key_env,
                timeout_s=ai.timeout_s,
            )
        else:
            ai = AISettings(
                enabled=ai.enabled,
                provider=_env_choice(env, "LOGIC_VOICE_AI_PROVIDER", ai.provider, {"ollama", "openai", "anthropic"}),
                base_url=env.get("LOGIC_VOICE_AI_BASE_URL", ai.base_url),
                model=env.get("LOGIC_VOICE_AI_MODEL", ai.model),
                api_key_env=ai.api_key_env,
                timeout_s=ai.timeout_s,
            )
        return cls(
            audio=audio,
            vosk=vosk,
            wake=wake,
            debounce_s=debounce_s,
            recording_guard=recording_guard,
            listening_on_launch=listening_on_launch,
            hotkey=hotkey,
            pedal=pedal,
            midi=midi,
            redo=redo,
            ai=ai,
            ui=ui,
            log_level=log_level,
        )


def load_runtime(path: Path | None, env: Mapping[str, str] | None = None) -> AppConfig:
    source = os.environ if env is None else env
    if path is not None:
        return AppConfig.load(path, source)
    default = Path("config.json")
    if default.exists():
        return AppConfig.load(default, source)
    return AppConfig.defaults(source)


def _audio(raw: object) -> AudioSettings:
    data = _object(raw, "audio")
    _keys(data, {"input_device", "sample_rate", "rms_threshold", "vad"}, "audio")
    device = data.get("input_device", None)
    if isinstance(device, bool) or (
        device is not None and not isinstance(device, (str, int))
    ):
        raise ConfigError("audio.input_device must be a name, an index, or null")
    rate = data.get("sample_rate", 16000)
    if rate != 16000:
        raise ConfigError("audio.sample_rate must be 16000 for the small English Vosk model")
    threshold = data.get("rms_threshold", 0.015)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 <= float(threshold) <= 1:
        raise ConfigError("audio.rms_threshold must be a number from 0 to 1")
    vad = data.get("vad", "energy")
    if vad not in {"energy", "rms", "webrtc"}:
        raise ConfigError("audio.vad must be energy or webrtc")
    return AudioSettings(
        input_device=device if not isinstance(device, str) else device,
        sample_rate=16000,
        rms_threshold=float(threshold),
        vad=str(vad),
    )


def _vosk(raw: object) -> VoskSettings:
    data = _object(raw, "vosk")
    _keys(data, {"model_path", "max_bar", "loop_max", "word_limit"}, "vosk")
    return VoskSettings(
        model_path=_str(data, "model_path", "models/vosk-model-small-en-us-0.15"),
        max_bar=_int(data, "max_bar", 64, 1, 512),
        loop_max=_int(data, "loop_max", 32, 1, 64),
        word_limit=_int(data, "word_limit", 20, 0, 100),
    )


def _wake(raw: object) -> WakeSettings:
    data = _object(raw, "wake")
    _keys(data, {"enabled", "words", "armed_window_s", "stop_words"}, "wake")
    words = _normalized_phrases(data.get("words", ["hey logic", "computer"]), "wake.words")
    stops = _normalized_phrases(data.get("stop_words", ["stop"]), "wake.stop_words")
    if not words:
        raise ConfigError("wake.words needs at least one phrase")
    if not stops:
        raise ConfigError("wake.stop_words needs at least one phrase")
    return WakeSettings(
        enabled=_bool(data, "enabled", True),
        words=tuple(words),
        armed_window_s=_float(data, "armed_window_s", 6.0, 0.5, 30.0),
        stop_words=tuple(stops),
    )


def _pedal(raw: object) -> PedalSettings:
    data = _object(raw, "pedal")
    _keys(data, {"enabled", "port", "type", "number", "channel", "debounce_s"}, "pedal")
    port = data.get("port", None)
    if port is not None and not isinstance(port, str):
        raise ConfigError("pedal.port must be a string or null")
    kind = data.get("type", "cc")
    if kind not in {"cc", "note"}:
        raise ConfigError("pedal.type must be cc or note")
    channel = data.get("channel", None)
    if channel is not None:
        channel = _bare_int(channel, "pedal.channel", 1, 16)
    return PedalSettings(
        enabled=_bool(data, "enabled", False),
        port=port,
        type=str(kind),
        number=_int(data, "number", 64, 0, 127),
        channel=channel,
        debounce_s=_float(data, "debounce_s", 0.3, 0.0, 2.0),
    )


def _midi(raw: object) -> MidiSettings:
    data = _object(raw, "midi")
    _keys(
        data,
        {
            "out_port",
            "clock_port",
            "channel",
            "fallback_bpm",
            "beats_per_bar",
            "fps",
            "smpte_offset_hours",
            "mmc_device_id",
            "event_gap_s",
            "assume_cycle_on",
        },
        "midi",
    )
    fps = data.get("fps", 25)
    if fps not in (24, 25, 30):
        raise ConfigError("midi.fps must be 24, 25, or 30")
    return MidiSettings(
        out_port=_str(data, "out_port", "IAC Driver Bus 1"),
        clock_port=_str(data, "clock_port", "IAC Driver Bus 1"),
        channel=_int(data, "channel", 16, 1, 16),
        fallback_bpm=_float(data, "fallback_bpm", 120.0, 20.0, 400.0),
        beats_per_bar=_int(data, "beats_per_bar", 4, 1, 16),
        fps=int(fps),
        smpte_offset_hours=_int(data, "smpte_offset_hours", 1, 0, 23),
        mmc_device_id=_int(data, "mmc_device_id", 127, 0, 127),
        event_gap_s=_float(data, "event_gap_s", 0.15, 0.0, 5.0),
        assume_cycle_on=_bool(data, "assume_cycle_on", False),
    )


def _redo(raw: object) -> RedoSettings:
    data = _object(raw, "redo")
    _keys(data, {"discard_mode", "rewind", "event_gap_s"}, "redo")
    return RedoSettings(
        discard_mode=_choice(data, "discard_mode", "discard_cc", {"discard_cc", "undo"}),
        rewind=_choice(data, "rewind", "auto", {"auto", "last_punch", "cycle_start", "beginning"}),
        event_gap_s=_float(data, "event_gap_s", 0.15, 0.0, 5.0),
    )


def _ai(raw: object) -> AISettings:
    data = _object(raw, "ai")
    _keys(data, {"enabled", "provider", "base_url", "model", "api_key_env", "timeout_s"}, "ai")
    return AISettings(
        enabled=_bool(data, "enabled", False),
        provider=_choice(data, "provider", "ollama", {"ollama", "openai", "anthropic"}),
        base_url=_str(data, "base_url", "http://127.0.0.1:11434"),
        model=_str(data, "model", "llama3.2"),
        api_key_env=_str(data, "api_key_env", "LOGIC_VOICE_AI_API_KEY"),
        timeout_s=_float(data, "timeout_s", 30.0, 1.0, 120.0),
    )


def _object(raw: object, where: str) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be an object")
    return raw


def _keys(data: dict, allowed: set[str], where: str) -> None:
    extra = set(data) - allowed
    if extra:
        raise ConfigError(f"Unknown {where} settings: {', '.join(sorted(extra))}")


def _bool(data: dict, key: str, default: bool) -> bool:
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, bool):
        raise ConfigError(f"{key} must be true or false")
    return value


def _str(data: dict, key: str, default: str) -> str:
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, str):
        raise ConfigError(f"{key} must be a string")
    return value


def _int(data: dict, key: str, default: int, low: int, high: int) -> int:
    if key not in data:
        return default
    return _bare_int(data[key], key, low, high)


def _bare_int(value: object, key: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key} must be an integer")
    if value < low or value > high:
        raise ConfigError(f"{key} must be from {low} to {high}")
    return value


def _float(data: dict, key: str, default: float, low: float, high: float) -> float:
    if key not in data:
        return default
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} must be a number")
    number = float(value)
    if number < low or number > high:
        raise ConfigError(f"{key} must be from {low} to {high}")
    return number


def _choice(data: dict, key: str, default: str, choices: set[str]) -> str:
    value = _str(data, key, default)
    if value not in choices:
        raise ConfigError(f"{key} must be one of {', '.join(sorted(choices))}")
    return value


def _normalized_phrases(raw: object, where: str) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(item, str) and item.strip() for item in raw):
        raise ConfigError(f"{where} must be a list of phrases")
    phrases = []
    for item in raw:
        phrase = normalize_transcript(item)
        if phrase:
            phrases.append(phrase)
    return phrases


def _env_flag(env: Mapping[str, str], name: str) -> bool | None:
    if name not in env:
        return None
    value = env[name].strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be 1/0, true/false, yes/no, or on/off")


def _env_choice(env: Mapping[str, str], name: str, default: str, choices: set[str]) -> str:
    value = env.get(name, default)
    if value not in choices:
        raise ConfigError(f"{name} must be one of {', '.join(sorted(choices))}")
    return value

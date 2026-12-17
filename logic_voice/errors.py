"""Error types. None of these perform I/O."""

from __future__ import annotations


class ConfigError(ValueError):
    """The JSON config is missing or contradicts itself."""


class ValidationError(ValueError):
    """An action list is not in the allowlist."""


class AIDisabled(RuntimeError):
    """The optional AI brain is off, so no request is sent."""


class AITransportError(RuntimeError):
    """The opt-in AI endpoint could not be reached."""


class MIDIPortError(RuntimeError):
    """The requested MIDI port is not available. Hardware ports are not guessed."""


class AppleScriptError(RuntimeError):
    """System Events could not deliver a keystroke to Logic Pro."""


class AudioUnavailable(RuntimeError):
    """The microphone library or chosen input device is not available."""


class MenuBarUnavailable(RuntimeError):
    """The macOS menu bar UI cannot run in this environment."""

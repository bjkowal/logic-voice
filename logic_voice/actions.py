"""Allowlisted Logic actions.

The offline parser, the redo macro, and the optional AI brain all build these
objects. Anything that is not in ALLOWLIST is rejected. There is no action for
shell commands, raw keystroke strings, or arbitrary MIDI.
"""

from __future__ import annotations

from dataclasses import dataclass

from logic_voice.errors import ValidationError

MAX_ACTIONS = 16


@dataclass(frozen=True)
class Field:
    kind: str
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()
    optional: bool = False


ALLOWLIST: dict[str, dict[str, Field]] = {
    "play": {},
    "stop": {},
    "record": {},
    "go_to_beginning": {},
    "undo": {},
    "redo_take": {},
    "metronome": {},
    "count_in": {},
    "cycle": {},
    "cycle_on": {},
    "cycle_off": {},
    "go_to_bar": {"bar": Field("int", 1, 9999)},
    "loop_range": {
        "start_bar": Field("int", 1, 9999),
        "end_bar": Field("int", 1, 9999),
    },
    "loop_bars": {
        "bars": Field("int", 1, 512),
        "start_bar": Field("int", 1, 9999, optional=True),
    },
    "create_marker": {},
    "delete_marker": {},
    "next_marker": {},
    "previous_marker": {},
    "go_to_marker": {"index": Field("int", 1, 20)},
    "new_audio_track": {},
    "delete_track": {},
    "next_track": {},
    "previous_track": {},
    "mute": {},
    "solo": {},
    "record_enable": {},
    "input_monitoring": {},
    "volume": {
        "level": Field(
            "str",
            choices=("louder", "much_louder", "quieter", "much_quieter"),
        )
    },
    "next_take": {},
    "previous_take": {},
    "flatten_takes": {},
    "delete_take": {},
    "discard_recording": {},
    "select_all_regions": {},
    "locators_by_marker": {},
    "sleep": {},
    "wake_up": {},
}

# While a take is rolling, sung words must not fire transport or edits.
# stop covers "stop" and "abort". redo_take covers "again".
# discard_recording covers "discard take".
RECORDING_GUARD_ACTIONS = frozenset({"stop", "redo_take", "discard_recording"})

# Stop is the safety word. It is never swallowed by the cooldown.
DEBOUNCE_BYPASS = frozenset({"stop"})


@dataclass(frozen=True)
class Action:
    name: str
    bar: int | None = None
    start_bar: int | None = None
    end_bar: int | None = None
    bars: int | None = None
    index: int | None = None
    level: str | None = None

    def debounce_key(self) -> str:
        parts = [self.name]
        for field in ("bar", "start_bar", "end_bar", "bars", "index", "level"):
            value = getattr(self, field)
            if value is not None:
                parts.append(str(value))
        return ":".join(parts)

    def describe(self) -> str:
        label = self.name.replace("_", " ")
        extras: list[str] = []
        if self.bar is not None:
            extras.append(f"bar {self.bar}")
        if self.start_bar is not None:
            extras.append(f"from {self.start_bar}")
        if self.end_bar is not None:
            extras.append(f"to {self.end_bar}")
        if self.bars is not None:
            extras.append(f"{self.bars} bars")
        if self.index is not None:
            extras.append(str(self.index))
        if self.level is not None:
            extras.append(self.level.replace("_", " "))
        if not extras:
            return label
        return f"{label} ({' '.join(extras)})"

    def as_dict(self) -> dict[str, object]:
        data: dict[str, object] = {"action": self.name}
        for field in ("bar", "start_bar", "end_bar", "bars", "index", "level"):
            value = getattr(self, field)
            if value is not None:
                data[field] = value
        return data


def _coerce(field: Field, value: object, key: str) -> object:
    if field.kind == "int":
        # bool is a subclass of int; reject it so true cannot become bar 1.
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"{key} must be an integer")
        if field.minimum is not None and value < field.minimum:
            raise ValidationError(f"{key} must be >= {field.minimum}")
        if field.maximum is not None and value > field.maximum:
            raise ValidationError(f"{key} must be <= {field.maximum}")
        return value
    if field.kind == "str":
        if not isinstance(value, str) or value not in field.choices:
            raise ValidationError(f"{key} must be one of {', '.join(field.choices)}")
        return value
    raise ValidationError(f"unknown field type for {key}")


def validate_action_object(raw: object) -> Action:
    """Build one Action from a JSON object, or raise ValidationError."""
    if not isinstance(raw, dict):
        raise ValidationError("each action must be a JSON object")
    if "action" not in raw:
        raise ValidationError("action object is missing 'action'")
    name = raw["action"]
    if not isinstance(name, str) or name not in ALLOWLIST:
        raise ValidationError(f"action is not allowlisted: {name!r}")
    spec = ALLOWLIST[name]
    unknown = set(raw) - {"action"} - set(spec)
    if unknown:
        raise ValidationError(f"unexpected fields on {name}: {', '.join(sorted(unknown))}")
    missing = [key for key, field in spec.items() if not field.optional and key not in raw]
    if missing:
        raise ValidationError(f"{name} is missing {', '.join(missing)}")
    kwargs: dict[str, object] = {"name": name}
    for key, field in spec.items():
        if key not in raw:
            continue
        kwargs[key] = _coerce(field, raw[key], key)
    action = Action(**kwargs)  # type: ignore[arg-type]
    if action.name == "loop_range":
        if action.end_bar is None or action.start_bar is None or action.end_bar <= action.start_bar:
            raise ValidationError("end_bar must be greater than start_bar")
    return action


def validate_payload(payload: object) -> tuple[Action, ...]:
    """Validate a whole AI response. Extra top-level keys are rejected."""
    if not isinstance(payload, dict):
        raise ValidationError("AI payload must be a JSON object")
    unknown = set(payload) - {"actions"}
    if unknown:
        raise ValidationError(f"unexpected payload fields: {', '.join(sorted(unknown))}")
    raw_actions = payload.get("actions")
    if not isinstance(raw_actions, list):
        raise ValidationError("actions must be a list")
    if len(raw_actions) > MAX_ACTIONS:
        raise ValidationError(f"at most {MAX_ACTIONS} actions are allowed")
    return tuple(validate_action_object(item) for item in raw_actions)


def allowlist_prompt() -> str:
    """The instruction block shown to the optional AI brain. Built from ALLOWLIST."""
    lines = [
        "Convert one spoken request into Logic Pro actions.",
        'Return JSON only, shaped exactly as {"actions": [ ... ]}.',
        "Each object needs an 'action' name and only the fields listed for it.",
        "Use only these actions:",
    ]
    for name, spec in ALLOWLIST.items():
        if not spec:
            lines.append(f"- {name}")
            continue
        fields = []
        for key, field in spec.items():
            if field.kind == "int":
                span = f"integer {field.minimum}..{field.maximum}"
            else:
                span = "one of " + ", ".join(field.choices)
            optional = " optional" if field.optional else ""
            fields.append(f"{key} ({span}{optional})")
        lines.append(f"- {name}: " + "; ".join(fields))
    lines.extend(
        [
            "loop_range end_bar is the right locator and must be greater than start_bar.",
            "A four bar loop starting at bar 12 is loop_range start_bar 12 end_bar 16.",
            "Map click/metronome to metronome, record/hit record to record, and again/redo to redo_take.",
            "If the phrase is not a Logic command, return {\"actions\": []}.",
            "Never emit shell, keystroke, osascript, raw_midi, system, or any name that is not listed.",
        ]
    )
    return "\n".join(lines)

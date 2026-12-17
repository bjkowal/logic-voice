"""Fixed Logic Pro CC map on channel 16.

CC numbers are code, not config, so the wizard, the README, and the tests
describe one map. Value is 127 except relative volume.

Previous Take is CC 38 and Next Take is CC 39. Older SL-REC templates swapped
those two; this map does not.
"""

from __future__ import annotations

CHANNEL = 16

CC: dict[str, int] = {
    "metronome": 28,
    "input_monitoring": 29,
    "create_marker": 30,
    "delete_marker": 31,
    "new_audio_track": 32,
    "go_to_beginning": 33,
    "relative_volume": 35,
    "select_all_regions": 36,
    "previous_take": 38,
    "next_take": 39,
    "play": 40,
    "mute": 41,
    "solo": 42,
    "record_enable": 43,
    "delete_track": 44,
    "record": 45,
    "stop": 47,
    "previous_track": 48,
    "next_track": 49,
    "cycle": 52,
    "previous_marker": 53,
    "next_marker": 54,
    "locators_by_marker": 55,
    "left_locator": 76,
    "right_locator": 77,
    "flatten_takes": 78,
    "delete_take": 79,
    "discard_recording": 80,
    "count_in": 81,
}

VOLUME_VALUES: dict[str, int] = {
    "louder": 10,
    "much_louder": 20,
    "quieter": 118,
    "much_quieter": 108,
}

# Go to marker 1 is CC 56. Go to marker 20 is CC 75.
MARKER_CC_FIRST = 56

if CC["previous_take"] != 38 or CC["next_take"] != 39:
    raise RuntimeError("Previous Take must be CC 38 and Next Take must be CC 39")


def marker_cc(index: int) -> int:
    if isinstance(index, bool) or not isinstance(index, int):
        raise TypeError("marker index must be an integer")
    if index < 1 or index > 20:
        raise ValueError("marker index must be from 1 to 20")
    return MARKER_CC_FIRST + index - 1


def cc_status(channel: int = CHANNEL) -> int:
    if isinstance(channel, bool) or not isinstance(channel, int):
        raise TypeError("MIDI channel must be an integer")
    if channel < 1 or channel > 16:
        raise ValueError("MIDI channel must be from 1 to 16")
    return 0xB0 | (channel - 1)


def cc_bytes(cc: int, value: int = 127, channel: int = CHANNEL) -> bytes:
    if isinstance(cc, bool) or not isinstance(cc, int) or not 0 <= cc <= 127:
        raise ValueError("CC number must be 0..127")
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 127:
        raise ValueError("CC value must be 0..127")
    return bytes((cc_status(channel), cc, value))


def named_cc_bytes(name: str, channel: int = CHANNEL, value: int = 127) -> bytes:
    if name not in CC:
        raise KeyError(name)
    if name == "relative_volume":
        raise ValueError("relative volume needs louder/quieter, not a generic 127")
    return cc_bytes(CC[name], value, channel)


def volume_bytes(level: str, channel: int = CHANNEL) -> bytes:
    if level not in VOLUME_VALUES:
        raise ValueError(f"unknown volume level {level}")
    return cc_bytes(CC["relative_volume"], VOLUME_VALUES[level], channel)

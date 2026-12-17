"""CC bytes, MMC Locate, and MIDI-clock tempo."""

import pytest

from logic_voice.midi_io import is_iac_bus1, resolve_port
from logic_voice.midi_map import (
    CC,
    VOLUME_VALUES,
    cc_bytes,
    marker_cc,
    named_cc_bytes,
    volume_bytes,
)
from logic_voice.tempo import TempoTracker
from logic_voice.timecode import bars_to_smpte, locate_bar_sysex, mmc_locate_sysex
from logic_voice.errors import MIDIPortError

EXPECTED = {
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


def test_cc_map_and_channel_16():
    assert CC == EXPECTED
    assert CC["previous_take"] == 38
    assert CC["next_take"] == 39
    assert CC["previous_take"] != CC["next_take"]
    for name, number in EXPECTED.items():
        if name == "relative_volume":
            continue
        assert named_cc_bytes(name) == bytes([0xBF, number, 127])
    assert cc_bytes(40, 127, 16)[0] == 0xBF
    with pytest.raises(ValueError):
        cc_bytes(40, 127, 0)
    with pytest.raises(ValueError):
        cc_bytes(40, 127, 17)


def test_volume_values_are_not_127():
    assert VOLUME_VALUES == {
        "louder": 10,
        "much_louder": 20,
        "quieter": 118,
        "much_quieter": 108,
    }
    assert volume_bytes("louder") == bytes([0xBF, 35, 10])
    assert volume_bytes("much_louder") == bytes([0xBF, 35, 20])
    assert volume_bytes("quieter") == bytes([0xBF, 35, 118])
    assert volume_bytes("much_quieter") == bytes([0xBF, 35, 108])


def test_marker_ccs_are_56_through_75():
    assert marker_cc(1) == 56
    assert marker_cc(20) == 75
    assert [marker_cc(index) for index in range(1, 21)] == list(range(56, 76))
    with pytest.raises(ValueError):
        marker_cc(0)
    with pytest.raises(ValueError):
        marker_cc(21)


def test_mmc_locate_bytes():
    bar_one = locate_bar_sysex(1, bpm=120, beats_per_bar=4, fps=25, offset_hours=1)
    assert bar_one == bytes(
        [0xF0, 0x7F, 0x7F, 0x06, 0x44, 0x06, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0xF7]
    )
    bar_two = locate_bar_sysex(2, bpm=120, beats_per_bar=4, fps=25, offset_hours=1)
    assert bar_two[0] == 0xF0 and bar_two[-1] == 0xF7
    assert bar_two[7:12] == bytes([1, 0, 2, 0, 0])
    fractional = locate_bar_sysex(2, bpm=100, beats_per_bar=4, fps=25, offset_hours=1)
    assert fractional[7:12] == bytes([1, 0, 2, 10, 0])
    assert bars_to_smpte(1, bpm=90, fps=25, offset_hours=1)[:4] == (1, 0, 0, 0)
    assert mmc_locate_sysex(1, 0, 0, 0)[3:7] == bytes([0x06, 0x44, 0x06, 0x01])


def test_tempo_from_midi_clock_and_fallback():
    idle = TempoTracker(fallback_bpm=90)
    idle.observe_clock(0.0)
    idle.observe_clock(0.02)
    assert idle.current_bpm() == 90
    tracker = TempoTracker(fallback_bpm=100)
    moment = 0.0
    interval = 0.5 / 24
    for _ in range(24):
        tracker.observe_clock(moment)
        moment += interval
    assert tracker.current_bpm() == pytest.approx(120, abs=0.2)
    tracker.observe_clock(moment + 5)
    assert tracker.current_bpm() == pytest.approx(120, abs=0.2)
    tracker.reset_clock_gap()
    assert tracker.current_bpm() == pytest.approx(120, abs=0.2)


def test_port_resolver_never_guesses_hardware():
    available = ["MOTU M6", "IAC Driver Bus 2", "IAC Driver Bus 10"]
    with pytest.raises(MIDIPortError):
        resolve_port(available, "IAC Driver Bus 1")
    with pytest.raises(MIDIPortError):
        resolve_port(["MOTU M6"], "MOTU M6 missing")
    assert resolve_port(["MOTU M6", "IAC Driver Bus 1"], "IAC Driver Bus 1") == "IAC Driver Bus 1"
    assert resolve_port(["MOTU M6", "IAC Driver IAC Bus 1"], "auto") == "IAC Driver IAC Bus 1"
    assert is_iac_bus1("IAC Driver Bus 10") is False
    assert is_iac_bus1("IAC Driver Bus 1") is True

"""Offline phrase coverage."""

from logic_voice.commands import parse_phrase, parse_transcript
from logic_voice.textutil import number_to_words, replace_number_words

EXACT_CASES = [
    ("play", "play"),
    ("stop", "stop"),
    ("abort", "stop"),
    ("abort take", "stop"),
    ("record", "record"),
    ("start recording", "record"),
    ("go to beginning", "go_to_beginning"),
    ("go to the beginning", "go_to_beginning"),
    ("start", "go_to_beginning"),
    ("from the top", "go_to_beginning"),
    ("undo", "undo"),
    ("again", "redo_take"),
    ("go again", "redo_take"),
    ("redo take", "redo_take"),
    ("metronome", "metronome"),
    ("click", "metronome"),
    ("count in", "count_in"),
    ("loop on", "cycle_on"),
    ("loop off", "cycle_off"),
    ("cycle", "cycle"),
    ("create marker", "create_marker"),
    ("delete marker", "delete_marker"),
    ("next marker", "next_marker"),
    ("previous marker", "previous_marker"),
    ("new audio track", "new_audio_track"),
    ("delete track", "delete_track"),
    ("next track", "next_track"),
    ("previous track", "previous_track"),
    ("mute", "mute"),
    ("solo", "solo"),
    ("arm", "record_enable"),
    ("record enable", "record_enable"),
    ("input monitoring", "input_monitoring"),
    ("next take", "next_take"),
    ("previous take", "previous_take"),
    ("flatten takes", "flatten_takes"),
    ("delete take", "delete_take"),
    ("discard recording", "discard_recording"),
    ("discard take", "discard_recording"),
    ("select all", "select_all_regions"),
    ("sleep", "sleep"),
    ("wake up", "wake_up"),
]


def test_exact_phrases():
    for phrase, name in EXACT_CASES:
        action = parse_phrase(phrase)
        assert action is not None, phrase
        assert action.name == name


def test_volume_levels():
    assert parse_phrase("louder").level == "louder"
    assert parse_phrase("much louder").level == "much_louder"
    assert parse_phrase("quieter").level == "quieter"
    assert parse_phrase("much quieter").level == "much_quieter"


def test_bars_loops_and_markers():
    bar = parse_phrase("go to bar 12")
    assert bar is not None and bar.bar == 12
    spoken = parse_transcript("go to bar twelve")
    assert spoken is not None and spoken.bar == 12
    spoken = parse_transcript("Go to bar twenty one.")
    assert spoken is not None and spoken.bar == 21
    loop = parse_transcript("loop four to eight")
    assert loop is not None and (loop.start_bar, loop.end_bar) == (4, 8)
    bars = parse_transcript("loop 4 bars")
    assert bars is not None and bars.bars == 4
    one = parse_phrase("loop 1 bar")
    assert one is not None and one.bars == 1
    marker = parse_transcript("go to marker twenty")
    assert marker is not None and marker.index == 20
    assert parse_phrase("go to marker 1").index == 1
    assert parse_phrase("go to marker 21") is None
    assert parse_phrase("go to marker 0") is None
    assert parse_phrase("go to bar 0") is None
    assert parse_phrase("loop 8 to 4") is None


def test_punctuation_and_unknown():
    assert parse_transcript("Play!").name == "play"
    assert parse_transcript("play the guitar") is None
    assert parse_transcript("hello there") is None


def test_number_words_round_trip():
    for number in range(0, 201):
        assert replace_number_words(number_to_words(number)) == str(number)
    assert replace_number_words("one hundred and five") == "105"
    assert replace_number_words("input monitoring") == "input monitoring"
    assert replace_number_words("loop four to eight") == "loop 4 to 8"

"""Wake word, sleep, debounce, recording guard, and the shared listening switch."""

from logic_voice.hotkey import HotkeyFilter, parse_hotkey
from logic_voice.pedal import PedalConfig, PedalDecoder, decode_midi_bytes, learn_pedal
from logic_voice.session import ListeningSwitch, VoiceSession
from logic_voice.status_text import listening_menu_label, menubar_title


def listening(**kwargs) -> VoiceSession:
    session = VoiceSession(**kwargs)
    session.set_listening(True, "test")
    return session


def test_wake_word_required_and_one_breath():
    session = listening(wake_enabled=True)
    assert session.interpret("play", 0).status == "ignored_wake"
    assert session.interpret("hey logic", 1).status == "armed"
    armed = session.interpret("play", 2)
    assert armed.status == "command" and armed.actions[0].name == "play"
    combined = listening().interpret("Hey, Logic! Record.", 0)
    assert combined.status == "command" and combined.actions[0].name == "record"
    both = listening().interpret("hey logic computer play", 0)
    assert both.actions[0].name == "play"


def test_window_expires_and_stop_still_works():
    session = listening(wake_enabled=True, armed_window_s=6, cooldown_s=0.45)
    assert session.interpret("stop", 0).status == "command"
    assert session.interpret("STOP!", 1).actions[0].name == "stop"
    session.interpret("hey logic", 2)
    assert session.interpret("play", 5).status == "command"
    assert session.interpret("record", 5.2).status == "command"
    assert session.interpret("play", 5.3).status == "ignored_debounce"
    assert session.interpret("mute", 20).status == "ignored_wake"


def test_sleep_and_wake_up():
    session = listening(wake_enabled=False)
    assert session.interpret("sleep", 0).status == "sleep"
    assert session.interpret("play", 1).status == "ignored_asleep"
    assert session.interpret("wake up", 2).status == "wake"
    assert session.interpret("play", 3).actions[0].name == "play"


def test_not_listening_ignores_voice():
    session = VoiceSession(wake_enabled=False)
    assert session.interpret("play", 0).status == "ignored_not_listening"
    assert session.interpret("stop", 1).status == "ignored_not_listening"


def test_debounce_is_per_command_and_stop_bypasses_it():
    session = listening(wake_enabled=False, cooldown_s=0.5)
    assert session.interpret("play", 0).status == "command"
    assert session.interpret("play", 0.2).status == "ignored_debounce"
    assert session.interpret("go to bar 4", 0.3).status == "command"
    assert session.interpret("go to bar 5", 0.4).status == "command"
    assert session.interpret("stop", 0.45).status == "command"


def test_recording_guard_allows_only_abort_phrases():
    session = listening(wake_enabled=True, recording_guard=True)
    session.recording = True
    assert session.interpret("again", 0).actions[0].name == "redo_take"
    assert session.interpret("go again", 2).actions[0].name == "redo_take"
    assert session.interpret("redo take", 4).actions[0].name == "redo_take"
    assert session.interpret("discard take", 6).actions[0].name == "discard_recording"
    assert session.interpret("abort", 8).actions[0].name == "stop"
    blocked = session.interpret("hey logic play", 10)
    assert blocked.status == "ignored_recording_guard"
    assert blocked.actions == ()
    assert session.interpret("hey logic delete take", 12).status == "ignored_recording_guard"
    assert session.interpret("hey logic mute", 14).status == "ignored_recording_guard"
    assert session.interpret("play", 16).status == "ignored_wake"
    lyrics = session.interpret("singing about the ocean", 18)
    assert lyrics.status == "ignored_wake"
    assert lyrics.actions == ()
    armed_lyrics = session.interpret("hey logic singing about the ocean", 19)
    assert armed_lyrics.status == "ignored_recording_guard"
    assert armed_lyrics.actions == ()


def test_guard_can_be_turned_off():
    session = listening(wake_enabled=False, recording_guard=False)
    session.recording = True
    assert session.interpret("play", 0).actions[0].name == "play"


def test_unk_is_ignored():
    session = listening(wake_enabled=False)
    assert session.interpret("[unk]", 0).status == "ignored_unk"
    assert session.interpret("play [unk]", 1).status == "ignored_unk"


def test_menu_hotkey_and_pedal_share_one_switch():
    session = VoiceSession()
    assert session.listening is False
    assert listening_menu_label(session.listening) == "Start Listening"
    assert menubar_title(False, False) == "○ LV"
    assert session.toggle_listening("menu_bar") is True
    assert session.toggle_listening("hotkey") is False
    assert session.toggle_listening("midi_pedal") is True
    assert session.listening is True
    assert session.last_toggle_source == "midi_pedal"
    assert listening_menu_label(True) == "Stop Listening"
    assert menubar_title(True, False) == "● LV"
    assert menubar_title(True, True) == "● REC"

    hotkey = HotkeyFilter(parse_hotkey("ctrl+alt+l"))
    pedal = PedalDecoder(PedalConfig("cc", 64, None), debounce_s=0.3)
    if hotkey.pressed("l", frozenset({"ctrl", "alt"})):
        session.toggle_listening("hotkey")
    assert session.listening is False
    press = decode_midi_bytes(bytes([0xB0, 64, 127]))
    if pedal.feed(press, 1.0):
        session.toggle_listening("midi_pedal")
    assert session.listening is True
    assert pedal.feed(press, 1.1) is False
    assert pedal.feed(decode_midi_bytes(bytes([0xB0, 64, 0])), 2.0) is False
    assert session.listening is True
    assert isinstance(session.listening_switch, ListeningSwitch)


def test_hotkey_parse_and_no_key_log():
    chord = parse_hotkey("ctrl+alt+l")
    filt = HotkeyFilter(chord)
    assert filt.pressed("l", frozenset({"ctrl", "alt"})) is True
    assert filt.pressed("l", frozenset({"ctrl"})) is False
    assert filt.pressed("k", frozenset({"ctrl", "alt"})) is False
    assert filt.pressed("a", frozenset({"cmd"})) is False
    assert set(filt.__dict__) == {"hotkey"}
    assert not hasattr(filt, "history")
    try:
        parse_hotkey("l")
    except ValueError:
        pass
    else:
        raise AssertionError("a bare key must not be a global hotkey")


def test_pedal_note_and_learn():
    decoder = PedalDecoder(PedalConfig("note", 36, 1), debounce_s=0.2)
    note_on = decode_midi_bytes(bytes([0x90, 36, 100]))
    note_off = decode_midi_bytes(bytes([0x80, 36, 0]))
    assert note_on.kind == "note_on"
    assert decoder.feed(note_on, 0) is True
    assert decoder.feed(note_off, 1) is False
    other_channel = decode_midi_bytes(bytes([0x91, 36, 100]))
    assert decoder.feed(other_channel, 2) is False
    learned = learn_pedal(decode_midi_bytes(bytes([0xB1, 67, 127])))
    assert learned is not None
    assert (learned.type, learned.number, learned.channel) == ("cc", 67, 2)
    assert learn_pedal(note_off) is None
    assert decode_midi_bytes(bytes([0xF8])).kind == "clock"

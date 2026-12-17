"""Terminal session. Works everywhere, including when the menu bar cannot."""

from __future__ import annotations

from logic_voice.errors import AudioUnavailable
from logic_voice.listen import list_input_devices
from logic_voice.status_text import cheat_sheet, format_result, format_status


def run_cli(application) -> None:
    print(format_status(application.engine.snapshot()))
    print(
        "Commands: toggle, wake, guard, status, mics, mic <index or name>, "
        "learn, learn-pedal, cheat, quit"
    )
    print("Anything else is treated as a phrase you said.")
    while True:
        try:
            line = input("logic-voice> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        text = line.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in {"quit", "exit"}:
            return
        if lowered == "toggle":
            application.toggle("cli")
            continue
        if lowered == "wake":
            state = application.engine.toggle_wake()
            print("Wake word ON" if state else "Wake word OFF")
            continue
        if lowered == "guard":
            state = application.engine.toggle_guard()
            print("Recording guard ON" if state else "Recording guard OFF")
            continue
        if lowered == "status":
            print(format_status(application.engine.snapshot()))
            continue
        if lowered == "cheat":
            print(cheat_sheet())
            continue
        if lowered == "mics":
            _print_mics()
            continue
        if lowered.startswith("mic "):
            application.select_mic(text[4:].strip())
            continue
        if lowered == "learn":
            application.run_learn(shutdown_after=False)
            continue
        if lowered == "learn-pedal":
            application.engine.begin_pedal_learn()
            print("Move the pedal once. The next press becomes the listening toggle.")
            continue
        result = application.engine.handle_transcript(text)
        print(format_result(result.status, application.engine.last_action, result.events))


def _print_mics() -> None:
    try:
        devices = list_input_devices()
    except AudioUnavailable as exc:
        print(exc)
        return
    if not devices:
        print("No input devices.")
        return
    for device in devices:
        print(f"{device['index']:>3}  {device['name']}  ({device['channels']} ch)")

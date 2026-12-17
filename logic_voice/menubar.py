"""macOS menu-bar icon. Importing this module does not import rumps."""

from __future__ import annotations

import sys

from logic_voice.errors import AudioUnavailable, MenuBarUnavailable
from logic_voice.listen import list_input_devices
from logic_voice.status_text import cheat_sheet, format_status, listening_menu_label, menubar_title


def run_menubar(application) -> None:
    if sys.platform != "darwin":
        raise MenuBarUnavailable(
            "The menu-bar icon is a macOS feature. Start with --ui cli on this machine."
        )
    try:
        import rumps
    except ImportError as exc:
        raise MenuBarUnavailable(
            "rumps is not installed. Run ./setup.sh on macOS, or start with --ui cli."
        ) from exc

    class LogicVoiceMenu(rumps.App):
        def __init__(self) -> None:
            super().__init__("Logic Voice", title="○ LV", quit_button=None)
            self.toggle_item = rumps.MenuItem("Start Listening", callback=self.on_toggle)
            self.heard_item = rumps.MenuItem("Heard: —", callback=lambda _sender: None)
            self.action_item = rumps.MenuItem("Action: —", callback=lambda _sender: None)
            items: list = [
                self.toggle_item,
                self.heard_item,
                self.action_item,
                None,
                rumps.MenuItem("Wake word", callback=self.on_wake),
                rumps.MenuItem("Recording guard", callback=self.on_guard),
                rumps.MenuItem("Send next MIDI Learn CC", callback=self.on_learn),
                rumps.MenuItem("Cheat sheet", callback=self.on_cheat),
            ]
            mics = _mic_items(application, rumps)
            if mics:
                items.append(None)
                items.extend(mics)
            items.extend([None, rumps.MenuItem("Quit Logic Voice", callback=self.on_quit)])
            self.menu = items

        @rumps.timer(0.4)
        def refresh(self, _sender) -> None:
            state = application.engine.snapshot()
            listening = bool(state["listening"])
            self.title = menubar_title(listening, bool(state["recording"]))
            self.toggle_item.title = listening_menu_label(listening)
            self.heard_item.title = "Heard: " + str(state["transcript"] or "—")[:80]
            self.action_item.title = "Action: " + str(state["action"] or "—")[:80]

        def on_toggle(self, _sender) -> None:
            application.toggle("menu_bar")

        def on_wake(self, _sender) -> None:
            enabled = application.engine.toggle_wake()
            print("Wake word ON" if enabled else "Wake word OFF")

        def on_guard(self, _sender) -> None:
            enabled = application.engine.toggle_guard()
            print("Recording guard ON" if enabled else "Recording guard OFF")

        def on_learn(self, _sender) -> None:
            step = application.send_next_learn()
            if step is None:
                rumps.notification("Logic Voice", "MIDI Learn", "Every command has been sent.")
                return
            rumps.notification(
                "Logic Voice",
                step.label,
                f"Sent CC {step.cc} value {step.value}. Learn it in Logic with Option-K.",
            )

        def on_cheat(self, _sender) -> None:
            print(cheat_sheet())
            print(format_status(application.engine.snapshot()))
            rumps.alert("Logic Voice commands", "The full cheat sheet was printed in the terminal.")

        def on_quit(self, _sender) -> None:
            rumps.quit_application()

    LogicVoiceMenu().run()


def _mic_items(application, rumps) -> list:
    try:
        devices = list_input_devices()
    except AudioUnavailable:
        return []
    items = []
    for device in devices:
        index = int(device["index"])
        name = str(device["name"])

        def choose(_sender, device_index=index, device_name=name) -> None:
            application.set_input_device(device_index)
            print(f"Input: {device_name}")

        items.append(rumps.MenuItem(f"Mic {index}: {name}", callback=choose))
    return items

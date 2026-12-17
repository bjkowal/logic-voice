"""Small local window: status, mic, wake word, learn, and the cheat sheet.

Tkinter is imported here only, and only when this window is opened.
"""

from __future__ import annotations

from logic_voice.errors import AudioUnavailable
from logic_voice.listen import list_input_devices
from logic_voice.status_text import cheat_sheet, format_result, format_status


def run_panel(application) -> None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Logic Voice")
    root.geometry("760x680")
    status = tk.StringVar(value=format_status(application.engine.snapshot()))

    def refresh() -> None:
        status.set(format_status(application.engine.snapshot()))
        root.after(250, refresh)

    tk.Label(root, textvariable=status, justify="left", anchor="nw").pack(fill="x", padx=12, pady=8)
    buttons = tk.Frame(root)
    buttons.pack(fill="x", padx=12)
    tk.Button(buttons, text="Start / Stop Listening", command=lambda: application.toggle("panel")).pack(
        side="left"
    )
    tk.Button(buttons, text="Wake word", command=application.engine.toggle_wake).pack(side="left", padx=6)
    tk.Button(buttons, text="Recording guard", command=application.engine.toggle_guard).pack(side="left")
    tk.Button(
        buttons,
        text="MIDI Learn step",
        command=lambda: _learn(application),
    ).pack(side="left", padx=6)

    names = _mic_names()
    if names:
        picked = tk.StringVar(value=names[0])

        def choose_mic(*_args) -> None:
            label = picked.get()
            index_text = label.split(":", 1)[0].strip()
            if index_text.isdigit():
                application.set_input_device(int(index_text))

        row = tk.Frame(root)
        row.pack(fill="x", padx=12, pady=8)
        tk.Label(row, text="Microphone").pack(side="left")
        menu = ttk.OptionMenu(row, picked, names[0], *names, command=lambda _value: choose_mic())
        menu.pack(side="left", padx=8)

    sheet = tk.Text(root, height=24, wrap="word")
    sheet.insert("1.0", cheat_sheet())
    sheet.configure(state="disabled")
    sheet.pack(fill="both", expand=True, padx=12, pady=8)

    phrase = tk.StringVar()
    entry = tk.Entry(root, textvariable=phrase)
    entry.pack(fill="x", padx=12)

    def submit(_event=None) -> None:
        spoken = phrase.get().strip()
        if not spoken:
            return
        result = application.engine.handle_transcript(spoken)
        phrase.set("")
        print(format_result(result.status, application.engine.last_action, result.events))

    entry.bind("<Return>", submit)
    tk.Button(root, text="Send phrase", command=submit).pack(pady=8)
    refresh()
    root.mainloop()


def _learn(application) -> None:
    step = application.send_next_learn()
    if step is None:
        print("MIDI Learn wizard is finished.")
        return
    print(f"Sent {step.label}: CC {step.cc} value {step.value}")


def _mic_names() -> list[str]:
    try:
        devices = list_input_devices()
    except AudioUnavailable:
        return []
    return [f"{device['index']}: {device['name']}" for device in devices]

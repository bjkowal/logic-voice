"""Interactive MIDI Learn. One CC at a time. Never touches Logic's preferences."""

from __future__ import annotations

from dataclasses import dataclass

from logic_voice.midi_map import CC, VOLUME_VALUES, marker_cc

# Spoken once, and present so a review can see the promise next to the wizard.
LEARN_INTRO = (
    "MIDI Learn Wizard\n"
    "Logic Voice never reads or writes ~/Library/Preferences/com.apple.logic.pro.cs.\n"
    "In Logic Pro press Option-K, select Learn New Assignment, then press Enter here.\n"
    "One controller message is sent at a time. Existing hardware assignments are left alone.\n"
    "Enter sends the CC, s skips, q quits.\n"
)

LEARN_ORDER: tuple[tuple[str, str], ...] = (
    ("Play", "play"),
    ("Stop", "stop"),
    ("Record", "record"),
    ("Go to Beginning", "go_to_beginning"),
    ("Metronome", "metronome"),
    ("Count-In", "count_in"),
    ("Cycle", "cycle"),
    ("Input Monitoring", "input_monitoring"),
    ("Create Marker", "create_marker"),
    ("Delete Marker", "delete_marker"),
    ("Previous Marker", "previous_marker"),
    ("Next Marker", "next_marker"),
    ("Locators by Marker", "locators_by_marker"),
    ("New Audio Track", "new_audio_track"),
    ("Delete Track", "delete_track"),
    ("Previous Track", "previous_track"),
    ("Next Track", "next_track"),
    ("Mute", "mute"),
    ("Solo", "solo"),
    ("Record Enable", "record_enable"),
    ("Select All Regions", "select_all_regions"),
    ("Previous Take", "previous_take"),
    ("Next Take", "next_take"),
    ("Flatten Takes", "flatten_takes"),
    ("Delete Take", "delete_take"),
    ("Discard Recording", "discard_recording"),
    ("Left Locator", "left_locator"),
    ("Right Locator", "right_locator"),
    ("Relative Volume", "relative_volume"),
)


@dataclass(frozen=True)
class LearnStep:
    label: str
    cc: int
    value: int
    note: str = ""


def learn_steps() -> tuple[LearnStep, ...]:
    steps: list[LearnStep] = []
    for label, key in LEARN_ORDER:
        if key == "relative_volume":
            steps.append(
                LearnStep(
                    label,
                    CC[key],
                    VOLUME_VALUES["louder"],
                    "One assignment for CC 35. Louder sends 10, much louder 20, "
                    "quieter 118, much quieter 108.",
                )
            )
        else:
            steps.append(LearnStep(label, CC[key], 127))
    for index in range(1, 21):
        steps.append(LearnStep(f"Go to Marker {index}", marker_cc(index), 127))
    return tuple(steps)


class LearnWizard:
    def __init__(self, steps: tuple[LearnStep, ...] | None = None) -> None:
        self.steps = learn_steps() if steps is None else steps
        self.index = 0

    @property
    def done(self) -> bool:
        return self.index >= len(self.steps)

    @property
    def current(self) -> LearnStep | None:
        if self.done:
            return None
        return self.steps[self.index]

    def advance(self) -> LearnStep | None:
        step = self.current
        if step is None:
            return None
        self.index += 1
        return step


def run_learn_wizard(
    send,
    *,
    input_fn=input,
    output_fn=print,
    steps: tuple[LearnStep, ...] | None = None,
    channel: int = 16,
) -> None:
    wizard = LearnWizard(steps)
    output_fn(LEARN_INTRO)
    output_fn(f"Channel {channel}.")
    while not wizard.done:
        step = wizard.current
        assert step is not None
        output_fn(
            f"[{wizard.index + 1}/{len(wizard.steps)}] {step.label}: CC {step.cc} value {step.value}"
        )
        if step.note:
            output_fn(f"  {step.note}")
        try:
            answer = input_fn("> ").strip().lower()
        except EOFError:
            output_fn("Stopped. No Logic preference file was changed.")
            return
        if answer == "q":
            output_fn("Stopped. No Logic preference file was changed.")
            return
        if answer != "s":
            send(step)
        wizard.advance()
    output_fn("Learn wizard finished. Logic Voice did not change any Logic preference file.")

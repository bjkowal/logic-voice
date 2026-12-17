"""SMPTE math and MMC Locate bytes.

Logic's default session is 25 fps with the timeline starting at 01:00:00:00.
Bar 1 is that offset. Later bars are beats_per_bar * 60 / bpm seconds later.
No MIDI library and no socket is imported here.
"""

from __future__ import annotations

from fractions import Fraction


def bars_to_smpte(
    bar: int,
    *,
    bpm: float,
    beats_per_bar: int = 4,
    fps: int = 25,
    offset_hours: int = 1,
) -> tuple[int, int, int, int, int]:
    """Return (hours, minutes, seconds, frames, subframes) for the start of ``bar``."""
    if isinstance(bar, bool) or not isinstance(bar, int) or bar < 1:
        raise ValueError("bar must be an integer >= 1")
    if isinstance(beats_per_bar, bool) or not isinstance(beats_per_bar, int) or beats_per_bar < 1:
        raise ValueError("beats_per_bar must be an integer >= 1")
    if fps not in (24, 25, 30):
        raise ValueError("fps must be 24, 25, or 30")
    if isinstance(offset_hours, bool) or not isinstance(offset_hours, int) or not 0 <= offset_hours <= 23:
        raise ValueError("SMPTE offset hours must be 0..23")
    bpm_value = Fraction(str(bpm)) if isinstance(bpm, float) else Fraction(bpm)
    if bpm_value <= 0:
        raise ValueError("bpm must be positive")
    beats = (bar - 1) * beats_per_bar
    total = Fraction(offset_hours * 3600) + (Fraction(beats) * Fraction(60) / bpm_value)
    whole = int(total)
    frames_exact = (total - whole) * fps
    # Adding 1/2 and truncating rounds half away from zero for positive numbers,
    # and leaves an exact integer frame unchanged (int(10 + 1/2) == 10).
    frames = int(frames_exact + Fraction(1, 2))
    if frames >= fps:
        frames -= fps
        whole += 1
    hours, remainder = divmod(whole, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours > 23:
        raise ValueError("SMPTE time is past 23:59:59")
    return hours, minutes, seconds, frames, 0


def mmc_locate_sysex(
    hours: int,
    minutes: int,
    seconds: int,
    frames: int,
    subframes: int = 0,
    device_id: int = 0x7F,
) -> bytes:
    """MMC Locate (command 0x44), the 13-byte form Logic listens for.

    F0 7F <device> 06 44 06 01 <hr> <mn> <sc> <fr> <ff> F7
    The 0x06 after 0x44 is the count of the six bytes that follow it
    (subcommand 0x01 plus five time bytes).
    """
    fields = (
        ("hours", hours, 23),
        ("minutes", minutes, 59),
        ("seconds", seconds, 59),
        ("frames", frames, 29),
        ("subframes", subframes, 99),
        ("device_id", device_id, 127),
    )
    for name, value, limit in fields:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > limit:
            raise ValueError(f"{name} is outside 0..{limit}")
    return bytes(
        (
            0xF0,
            0x7F,
            device_id,
            0x06,
            0x44,
            0x06,
            0x01,
            hours,
            minutes,
            seconds,
            frames,
            subframes,
            0xF7,
        )
    )


def locate_bar_sysex(
    bar: int,
    *,
    bpm: float,
    beats_per_bar: int = 4,
    fps: int = 25,
    offset_hours: int = 1,
    device_id: int = 0x7F,
) -> bytes:
    hours, minutes, seconds, frames, subframes = bars_to_smpte(
        bar,
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        fps=fps,
        offset_hours=offset_hours,
    )
    return mmc_locate_sysex(hours, minutes, seconds, frames, subframes, device_id)

"""Energy gate for the microphone stream.

Quiet frames become silence so the recognizer can end a phrase. Loud music
still reaches Vosk, and the restricted grammar turns it into ``[unk]``.
``webrtcvad`` is used only when it is already installed. It is not required,
because building it needs a C compiler.
"""

from __future__ import annotations

import logging


def rms_int16(pcm: bytes) -> float:
    if len(pcm) < 2:
        return 0.0
    count = len(pcm) // 2
    total = 0
    for index in range(count):
        sample = int.from_bytes(pcm[index * 2 : index * 2 + 2], "little", signed=True)
        total += sample * sample
    return (total / count) ** 0.5 / 32768.0


class EnergyGate:
    def __init__(self, threshold: float) -> None:
        if threshold < 0:
            raise ValueError("rms threshold must be >= 0")
        self.threshold = threshold

    def process(self, pcm: bytes) -> bytes:
        if self.threshold <= 0:
            return pcm
        if rms_int16(pcm) < self.threshold:
            return bytes(len(pcm))
        return pcm

    @staticmethod
    def rms(pcm: bytes) -> float:
        return rms_int16(pcm)


class WebRtcGate:
    """Optional adapter. Frames that VAD rejects are replaced with silence."""

    def __init__(self, vad: object, sample_rate: int, threshold: float) -> None:
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("webrtcvad sample rate must be 8000, 16000, 32000, or 48000")
        self.vad = vad
        self.sample_rate = sample_rate
        self.fallback = EnergyGate(threshold)
        self.frame_bytes = int(sample_rate * 0.03) * 2

    def process(self, pcm: bytes) -> bytes:
        if len(pcm) < self.frame_bytes:
            return self.fallback.process(pcm)
        voiced = False
        for start in range(0, len(pcm) - self.frame_bytes + 1, self.frame_bytes):
            frame = pcm[start : start + self.frame_bytes]
            try:
                voiced = bool(self.vad.is_speech(frame, self.sample_rate))  # type: ignore[attr-defined]
            except Exception:
                return self.fallback.process(pcm)
            if voiced:
                break
        if not voiced:
            return bytes(len(pcm))
        return pcm


def make_gate(kind: str, threshold: float, sample_rate: int) -> EnergyGate | WebRtcGate:
    if kind in {"energy", "rms"}:
        return EnergyGate(threshold)
    if kind == "webrtc":
        try:
            import webrtcvad
        except ImportError:
            logging.getLogger("logic_voice").warning(
                "webrtcvad is not installed. Using the energy gate, which needs no compiler."
            )
            return EnergyGate(threshold)
        return WebRtcGate(webrtcvad.Vad(2), sample_rate, threshold)
    raise ValueError("vad must be energy or webrtc")

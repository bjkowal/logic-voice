"""Microphone capture. sounddevice and vosk are imported only while listening.

Listening off closes the stream. The app does not keep the microphone open
in the background, and it does not change the system default input device.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
from pathlib import Path

from logic_voice.audio_gate import EnergyGate, make_gate
from logic_voice.errors import AudioUnavailable

LOG = logging.getLogger("logic_voice")


def list_input_devices() -> list[dict[str, object]]:
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise AudioUnavailable("sounddevice is not installed. Run ./setup.sh.") from exc
    found = []
    for index, device in enumerate(sd.query_devices()):
        if int(device["max_input_channels"]) < 1:
            continue
        found.append(
            {
                "index": index,
                "name": str(device["name"]),
                "channels": int(device["max_input_channels"]),
                "default_samplerate": float(device["default_samplerate"]),
            }
        )
    return found


class AudioListener:
    def __init__(
        self,
        *,
        model_path: str,
        grammar: str,
        device: str | int | None,
        sample_rate: int,
        gate: EnergyGate,
        on_text,
    ) -> None:
        self.model_path = model_path
        self.grammar = grammar
        self.device = device
        self.sample_rate = sample_rate
        self.gate = gate
        self.on_text = on_text
        self._queue: queue.Queue[bytes] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream = None
        self._recognizer = None

    def start(self) -> None:
        if not Path(self.model_path).is_dir():
            raise AudioUnavailable(
                f"Vosk model not found at {self.model_path}. "
                "Run ./scripts/download_vosk_model.sh"
            )
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
        except ImportError as exc:
            raise AudioUnavailable("vosk and sounddevice are required. Run ./setup.sh.") from exc
        model = Model(self.model_path)
        self._recognizer = KaldiRecognizer(model, self.sample_rate, self.grammar)

        def callback(indata, frames, time_info, status) -> None:
            if status:
                LOG.warning("audio: %s", status)
            self._queue.put(bytes(indata))

        self._stream = sd.RawInputStream(
            samplerate=self.sample_rate,
            blocksize=int(self.sample_rate * 0.2),
            device=self.device,
            dtype="int16",
            channels=1,
            callback=callback,
        )
        self._stream.start()
        self._thread = threading.Thread(target=self._loop, name="logic-voice-asr", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                LOG.warning("The input stream was already closed")
        thread = self._thread
        if thread is not None:
            thread.join(timeout=1.5)
        self._thread = None

    def _loop(self) -> None:
        recognizer = self._recognizer
        if recognizer is None:
            return
        while not self._stop.is_set():
            try:
                pcm = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if not recognizer.AcceptWaveform(self.gate.process(pcm)):
                continue
            try:
                result = json.loads(recognizer.Result())
            except json.JSONDecodeError:
                continue
            text = str(result.get("text") or "").strip()
            if text:
                self.on_text(text)


def build_gate(kind: str, threshold: float, sample_rate: int):
    return make_gate(kind, threshold, sample_rate)

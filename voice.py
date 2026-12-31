"""100% Offline Piper TTS Player & Offline 'Hey JARVIS' Wake-Word Listener."""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
from piper import PiperVoice
from scipy.signal import butter, sosfilt

VOICE_MODEL = Path(r"D:\AI\models\piper\en_GB-alan-medium.onnx")
HINDI_VOICE_MODEL = Path(r"D:\AI\models\piper\hi_IN-pratham-medium.onnx")
FALLBACK_VOICE_MODEL = Path(r"D:\AI\models\piper\en_US-ryan-high.onnx")
WHISPER_DIR = Path(r"D:\AI\models\whisper")
_VOICES: dict[str, PiperVoice] = {}
_WHISPER = None
_IS_SPEAKING = False
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _get_voice(hindi: bool = False) -> Optional[PiperVoice]:
    key = "hi" if hindi else "en"
    if key not in _VOICES:
        if hindi and HINDI_VOICE_MODEL.exists():
            _VOICES[key] = PiperVoice.load(str(HINDI_VOICE_MODEL))
        else:
            model_path = VOICE_MODEL if VOICE_MODEL.exists() else FALLBACK_VOICE_MODEL
            if model_path.exists():
                _VOICES[key] = PiperVoice.load(str(model_path))
    return _VOICES.get(key)


def _get_whisper():
    global _WHISPER
    if _WHISPER is None and WHISPER_DIR.exists():
        from faster_whisper import WhisperModel
        _WHISPER = WhisperModel(
            "small",
            device="cpu",
            compute_type="int8",
            download_root=str(WHISPER_DIR),
            local_files_only=True,
        )
    return _WHISPER


def stop_speaking() -> None:
    """Immediately stop any active audio playback."""
    global _IS_SPEAKING
    _IS_SPEAKING = False
    sd.stop()


def speak_text(text: str, on_level: Optional[Callable[[Optional[float]], None]] = None) -> None:
    """Synthesize and play text offline while streaming real audio RMS levels (0..1)."""
    global _IS_SPEAKING
    voice = _get_voice(hindi=bool(_DEVANAGARI_RE.search(text)))
    if voice is None:
        return
    chunks = [chunk.audio_int16_array for chunk in voice.synthesize(text)]
    if not chunks:
        return
    audio = (np.concatenate(chunks).astype(np.float32) / 32768.0) * 0.85
    sr = voice.config.sample_rate
    _IS_SPEAKING = True
    try:
        sd.play(audio, samplerate=sr, blocking=False)
        if on_level:
            step = max(1, sr // 15)
            for idx in range(0, len(audio), step):
                if not _IS_SPEAKING:
                    break
                seg = audio[idx : idx + step]
                rms = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
                on_level(min(1.0, rms * 4.5))
                sd.sleep(65)
            on_level(None)
        sd.wait()
    finally:
        _IS_SPEAKING = False


class VoiceListener:
    """100% Offline 'Hey JARVIS' wake-word listener; mic stays muted otherwise."""

    WAKE_RE = re.compile(r"\b(?:hey|ok|hi|hello|a)?\s*(?:jarvis|jarvice|jarves|jervis|charvis)\b|जार्विस", re.IGNORECASE)
    IDLE_TIMEOUT = 120.0

    def __init__(
        self,
        on_wake: Callable[[], None],
        on_command: Callable[[str], None],
        on_state: Callable[[str], None],
        on_level: Callable[[Optional[float]], None],
    ) -> None:
        self._on_wake = on_wake
        self._on_command = on_command
        self._on_state = on_state
        self._on_level = on_level
        self._force_listen_until = 0.0
        self._running = False

    def trigger_listen(self, seconds: float = 120.0) -> None:
        """Open mic for 2 minutes (refreshed after each command)."""
        self._force_listen_until = time.monotonic() + seconds
        self._on_state("listening")

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._running = False

    def _loop(self) -> None:
        sr = 16000
        block = int(sr * 0.25)  # 250ms chunks
        buf: list[np.ndarray] = []
        silent_chunks = 0
        speech_active = False
        model = _get_whisper()
        _get_voice(False)
        _get_voice(True)
        if model is None:
            return

        barge_hits = 0
        pre_roll: Optional[np.ndarray] = None
        with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block) as stream:
            while self._running:
                data, _ = stream.read(block)
                chunk = data[:, 0]
                rms = float(np.sqrt(np.mean(chunk * chunk)))

                if _IS_SPEAKING:
                    if rms > 0.036:
                        barge_hits += 1
                        buf.append(chunk.copy())
                        if barge_hits >= 2:
                            stop_speaking()
                            self._on_level(None)
                            self.trigger_listen(self.IDLE_TIMEOUT)
                            speech_active = True
                            silent_chunks = 0
                            barge_hits = 0
                    else:
                        barge_hits = 0
                        buf.clear()
                    pre_roll = chunk.copy()
                    continue

                barge_hits = 0
                awake = time.monotonic() < self._force_listen_until

                if awake:
                    self._on_level(min(1.0, rms * 8.0))

                if rms > 0.014:
                    if not speech_active and pre_roll is not None:
                        buf.append(pre_roll)
                    buf.append(chunk.copy())
                    speech_active = True
                    silent_chunks = 0
                    if len(buf) > 24:  # max ~6s utterance
                        silent_chunks = 4
                elif speech_active:
                    buf.append(chunk.copy())
                    silent_chunks += 1
                else:
                    pre_roll = chunk.copy()

                if speech_active and silent_chunks >= 2:
                    audio = np.concatenate(buf)
                    buf.clear()
                    speech_active = False
                    silent_chunks = 0
                    pre_roll = None
                    if len(audio) < sr * 0.22:
                        continue
                    sos = butter(4, 100, btype="highpass", fs=sr, output="sos")
                    audio = sosfilt(sos, audio).astype(np.float32)
                    peak = float(np.max(np.abs(audio)))
                    if peak > 0.005:
                        audio = (audio / peak) * 0.7

                    segments, _ = model.transcribe(
                        audio,
                        beam_size=1,
                        best_of=1,
                        without_timestamps=True,
                        condition_on_previous_text=False,
                        initial_prompt="Hey JARVIS, Sharingan mode on, Sharingan mode off, online on, online off, system status, open YouTube, close calculator, Jarvis kill.",
                        vad_filter=False,
                    )
                    text = " ".join(s.text.strip() for s in segments).strip()
                    if not text:
                        continue

                    if awake:
                        self._on_level(None)
                        cleaned = self.WAKE_RE.sub("", text).strip(" ,.!?")
                        if cleaned:
                            self._force_listen_until = time.monotonic() + self.IDLE_TIMEOUT
                            self._on_command(cleaned)
                            if time.monotonic() < self._force_listen_until:
                                self._on_state("listening")
                    else:
                        m = self.WAKE_RE.search(text)
                        if m:
                            after = text[m.end() :].strip(" ,.!?")
                            self._on_wake()
                            self.trigger_listen(self.IDLE_TIMEOUT)
                            if len(after) >= 2:
                                self._on_command(after)
                                if time.monotonic() < self._force_listen_until:
                                    self._on_state("listening")
                elif awake and time.monotonic() >= self._force_listen_until:
                    self._on_level(None)
                    self._on_state("ready")

"""
Speech-to-text using faster-whisper (runs locally, no per-request cost).

Waits for the guest to START talking, records until they stop, then
transcribes it. Returns an empty string if nobody spoke.
"""
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000
BLOCK = 1024
# RMS level below which a block counts as silence. If guests' voices are
# being missed (quiet laptop mic), lower this via STT_SILENCE_THRESHOLD in
# .env (e.g. 0.006) or raise the mic level in Windows sound settings.
SILENCE_THRESHOLD = float(os.getenv("STT_SILENCE_THRESHOLD", "0.01"))
SILENCE_DURATION = 1.2     # seconds of silence AFTER speech that ends recording
MAX_DURATION = 20          # hard cap on a single utterance, seconds
NO_SPEECH_TIMEOUT = 8      # default seconds to wait for the guest to start talking

# Vocabulary hint for Whisper. "iNovaTIC" is an invented word, so Whisper
# can't spell it from sound alone (it writes Novak, Novartik, innovatic...).
# Priming it with the correct spelling makes it far more likely to write it
# right. Kept short and as bare proper nouns (not a full English sentence) —
# a long English-language prompt would bias Whisper toward transcribing
# everything as English, which we don't want now that Turkish is supported.
VOCAB_PROMPT = "iNovaTIC, NovaTIC, EV3, Makeblock, Scratch."

# Whisper sometimes invents short filler from noise instead of returning
# nothing. These are never real questions, so treat them as "no speech".
# (English only for now — add Turkish equivalents here if you notice
# consistent hallucinations in Turkish testing.)
_HALLUCINATIONS = {"you", "bye", "thanks for watching", "thank you for watching"}


@dataclass
class Heard:
    """What the guest said. `language` is Whisper's guess (e.g. "en", "tr",
    "ha"); it is None when nobody spoke. `audio` is kept so a turn can be
    handed to Gemini for languages Whisper can't transcribe (Hausa)."""
    text: str = ""
    language: Optional[str] = None
    probability: float = 0.0
    audio: Optional[np.ndarray] = None


def _resolve_input_device():
    """
    Pick the mic device. Set INPUT_DEVICE in .env to a device index or a
    name substring (see check_mic.py for the list) to pin it explicitly —
    important on a shared kiosk PC where the Windows "default" device can
    silently change (e.g. someone plugs in headphones/a headset).
    Leave INPUT_DEVICE unset to keep using whatever Windows has as default.
    """
    choice = os.getenv("INPUT_DEVICE")
    if not choice:
        return None  # sounddevice will use the current Windows default

    if choice.isdigit():
        return int(choice)

    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0 and choice.lower() in dev["name"].lower():
            return idx

    print(f"⚠️  INPUT_DEVICE='{choice}' not found among input devices — "
          f"falling back to the Windows default. Run check_mic.py to see options.")
    return None


class SpeechToText:
    def __init__(self, model_size: str = "small"):
        # Force CPU: "auto" can pick CUDA even without the NVIDIA cuBLAS/cuDNN
        # libraries installed, which crashes with a "cublas64_12.dll not
        # found" error. int8 compute keeps this fast enough on CPU alone.
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        self.device = _resolve_input_device()

    def record_until_silence(self, no_speech_timeout: float = NO_SPEECH_TIMEOUT):
        """Wait for the guest to start talking, then record until they stop.

        Returns (audio, heard_speech). Silence only ends the recording AFTER
        speech has been heard — previously it could end before the guest had
        even started, if they paused >1.2s after the chime.
        """
        chunks = []
        silence_blocks_needed = int(SILENCE_DURATION * SAMPLE_RATE / BLOCK)
        no_speech_blocks = int(no_speech_timeout * SAMPLE_RATE / BLOCK)
        max_blocks = int(MAX_DURATION * SAMPLE_RATE / BLOCK)
        silent_count = 0
        heard_speech = False

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                             device=self.device) as stream:
            for i in range(max_blocks):
                block, _ = stream.read(BLOCK)
                chunks.append(block.copy())
                rms = float(np.sqrt(np.mean(block ** 2)))
                if rms >= SILENCE_THRESHOLD:
                    heard_speech = True
                    silent_count = 0
                else:
                    silent_count += 1

                if heard_speech and silent_count >= silence_blocks_needed:
                    break  # they spoke, then stopped
                if not heard_speech and i >= no_speech_blocks:
                    break  # nobody started talking in time

        audio = np.concatenate(chunks).flatten()
        peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
        if os.getenv("DEBUG_WAKE_WORD") == "1":
            print(f"   (mic peak {peak:.3f}, speech heard: {heard_speech})")
        if not heard_speech:
            print(f"(No speech heard — mic peak level {peak:.4f}. If you were talking, "
                  f"raise the mic level in Windows or lower STT_SILENCE_THRESHOLD.)")
        return audio, heard_speech

    def transcribe(self, audio: np.ndarray) -> Heard:
        # language=None lets Whisper auto-detect the language (English and
        # Turkish are transcribed here; Hausa is only *detected* here and then
        # handed to Gemini by main.py, because Whisper can't transcribe it).
        # vad_filter drops non-speech before Whisper sees it, which cuts
        # most invented phrases. Fall back to plain mode if VAD can't load.
        try:
            segments, info = self.model.transcribe(audio, language=None, beam_size=5,
                                                    vad_filter=True,
                                                    initial_prompt=VOCAB_PROMPT)
        except Exception as e:
            print(f"⚠️  VAD filter unavailable ({e}) — transcribing without it.")
            segments, info = self.model.transcribe(audio, language=None, beam_size=5,
                                                    initial_prompt=VOCAB_PROMPT)

        text = " ".join(seg.text.strip() for seg in segments).strip()
        if os.getenv("DEBUG_WAKE_WORD") == "1":
            print(f"   (detected language: {info.language}, "
                  f"confidence: {info.language_probability:.2f})")

        if text.lower().strip(" .!?,'\"") in _HALLUCINATIONS:
            text = ""
        return Heard(text=text, language=info.language,
                     probability=float(info.language_probability), audio=audio)

    def listen_and_transcribe(self, no_speech_timeout: float = NO_SPEECH_TIMEOUT) -> Heard:
        audio, heard_speech = self.record_until_silence(no_speech_timeout)
        if not heard_speech:
            return Heard()
        return self.transcribe(audio)

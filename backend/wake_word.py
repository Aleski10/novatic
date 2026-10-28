"""
Wake word detection for "Hey iNovaTIC".

Instead of a paid/approval-gated service (Picovoice) or a hard-to-train
custom model (openWakeWord), this repeatedly records short audio clips and
uses the same local Whisper model already powering transcription to check
whether the guest just said the wake phrase. No extra native dependencies,
no account approval needed, completely free.

Trade-off: slightly higher CPU use than a dedicated wake-word engine, and a
little slower to react (checks every ~2.5s) — fine for a lobby kiosk.
"""
import os

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000
CHUNK_SECONDS = 2.5    # how often it checks for the wake phrase
OVERLAP_SECONDS = 1.0  # keeps a bit of the previous chunk so the phrase
                        # isn't missed if it falls on a chunk boundary
SILENCE_RMS = 0.012    # skip transcribing near-silent chunks. RMS (average
                        # energy) instead of peak — a brief click/pop can
                        # spike the peak on an otherwise silent chunk, and
                        # Whisper tends to "hallucinate" plausible-sounding
                        # sentences (e.g. "you're right.", "fighting!") out
                        # of that kind of near-silence rather than genuinely
                        # transcribing nothing — RMS reflects real speech
                        # energy across the whole chunk, so it filters more
                        # of that out before it ever reaches the model.

# Variants to catch how Whisper might spell what it hears — it won't always
# transcribe "iNovaTIC" perfectly. Add more here if you notice it consistently
# mishearing it as something else. These are all actual observed mishearings
# of "hey iNovaTIC" from real testing (English), plus the expected Turkish
# phrasing ("merhaba/selam iNovaTIC" — "hello/hi iNovaTIC").
WAKE_PHRASES = [
    "hey inovatic", "hey inova tic", "hey enovatic", "hey e novatic",
    "hey novatic", "hey nova tic", "a inovatic", "hey inovate",
    "herinovati", "her inovati", "hey inovati", "neurotic",
    "merhaba inovatic", "merhaba nova tic", "selam inovatic", "selam nova tic",
    "sannu inovatic", "sannu nova tic",
]

# Real-world testing showed the exact-phrase list above still misses a lot
# of genuine attempts — "iNovaTIC" is just a hard word for a fast local
# model to nail consistently, even the base model. Rather than asking
# visitors to repeat themselves several times, anything starting with a
# greeting also triggers it. This trades a little precision (someone
# saying "hey" nearby for an unrelated reason could wake it) for much
# better recall, which matters more for a walk-up kiosk. Includes the
# Turkish greetings "merhaba" (hello) and "selam" (hi), and the Hausa
# greeting "sannu" (hello).
GREETING_STARTS = ("hey", "hi ", "hi,", "hai", "hello", "hallo", "merhaba", "selam", "sannu")


class WhisperWakeWordListener:
    def __init__(self, device=None, model_size: str = "base"):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        self.device = device
        self._overlap = np.zeros(int(SAMPLE_RATE * OVERLAP_SECONDS), dtype="float32")

    def _record_chunk(self) -> np.ndarray:
        audio = sd.rec(
            int(CHUNK_SECONDS * SAMPLE_RATE),
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=self.device,
        )
        sd.wait()
        audio = audio.flatten()
        combined = np.concatenate([self._overlap, audio])
        self._overlap = audio[-int(SAMPLE_RATE * OVERLAP_SECONDS):]
        return combined

    def _heard_wake_phrase(self, audio: np.ndarray) -> bool:
        # language=None auto-detects, so the Turkish "merhaba/selam iNovaTIC"
        # gets transcribed properly instead of being forced into a garbled
        # English guess.
        segments, _ = self.model.transcribe(audio, language=None, beam_size=1)
        text = " ".join(seg.text for seg in segments).lower().strip()
        if os.getenv("DEBUG_WAKE_WORD") == "1" and text:
            print(f"   (heard: \"{text}\")")
        if any(phrase in text for phrase in WAKE_PHRASES):
            return True
        return text.startswith(GREETING_STARTS)

    def wait_for_wake_word(self) -> None:
        while True:
            audio = self._record_chunk()
            rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) else 0.0
            if rms < SILENCE_RMS:
                continue
            if self._heard_wake_phrase(audio):
                return

    def close(self):
        pass


class KeyPressListener:
    """Fallback trigger for testing — press Enter instead of speaking the wake phrase."""

    def wait_for_wake_word(self) -> None:
        input("Press Enter to talk to NovaTIC (wake word listening disabled)... ")

    def close(self):
        pass


def get_listener() -> "WhisperWakeWordListener | KeyPressListener":
    if os.getenv("SKIP_WAKE_WORD") == "1":
        return KeyPressListener()

    device = os.getenv("INPUT_DEVICE")
    device = int(device) if device and device.isdigit() else None
    print('Listening continuously for "Hey iNovaTIC"...')
    return WhisperWakeWordListener(device=device)

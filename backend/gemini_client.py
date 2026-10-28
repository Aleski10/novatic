"""
Gemini support for languages the local pipeline can't handle (Hausa).

Why this exists: local Whisper can't transcribe Hausa usefully, and
ElevenLabs' model can't speak it. Gemini can do all three steps in Hausa:
  - gemini-3.5-transcribe   speech -> text (auto language detection)
  - a Gemini chat model     writes the reply in the guest's language
  - gemini-3.8-flash-tts    text -> speech (Hausa and Igbo supported)

Uses only the Python standard library (urllib), so nothing new to install.
Every model name is overridable from .env because Google renames models
often; run gemini_check.py after changing any of them.

PRIVACY NOTE: unlike the English/Turkish path (where only text leaves the
machine), the Hausa path uploads the guest's recorded voice to Google.
"""
import base64
import io
import json
import os
import urllib.error
import urllib.request
import wave

import numpy as np

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
VOCABULARY = ["iNovaTIC", "NovaTIC", "EV3", "Makeblock", "Scratch"]


class GeminiError(Exception):
    """Any failure talking to Gemini (network, bad key, bad model name...)."""


def _wav_bytes(pcm16: bytes, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16)
    return buf.getvalue()


def _text_of(resp: dict) -> str:
    """All visible text of the first candidate (skips 'thought' parts)."""
    out = []
    for cand in (resp.get("candidates") or [])[:1]:
        for part in (cand.get("content") or {}).get("parts") or []:
            if "text" in part and not part.get("thought"):
                out.append(part["text"])
    return "".join(out).strip()


class Gemini:
    def __init__(self, api_key, chat_model, transcribe_model, tts_model, voice):
        self.api_key = api_key
        self.chat_model = chat_model
        self.transcribe_model = transcribe_model
        self.tts_model = tts_model
        self.voice = voice

    @classmethod
    def from_env(cls):
        return cls(
            api_key=(os.getenv("GEMINI_API_KEY") or "").strip(),
            chat_model=os.getenv("GEMINI_CHAT_MODEL", "gemini-3.6-flash"),
            transcribe_model=os.getenv("GEMINI_TRANSCRIBE_MODEL", "gemini-3.5-transcribe"),
            tts_model=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
            voice=os.getenv("GEMINI_VOICE", "Kore"),
        )

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    # ---- low level -------------------------------------------------------
    def _post(self, model: str, body: dict, timeout: int = 40) -> dict:
        req = urllib.request.Request(
            f"{API_ROOT}/{model}:generateContent",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:400]
            hint = {
                400: "bad request (check the model name / request format)",
                401: "API key rejected",
                403: "API key not allowed for this model or region",
                404: "model name not found (Google renames models; see gemini_check.py)",
                429: "rate limit or quota reached",
            }.get(e.code, "")
            raise GeminiError(f"HTTP {e.code} {hint}: {detail}") from None
        except urllib.error.URLError as e:
            raise GeminiError(f"network error: {e.reason}") from None
        except TimeoutError:
            raise GeminiError("request timed out") from None

    # ---- the three steps -------------------------------------------------
    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        """Speech to text. `audio` is float32 mono in [-1, 1]. Language is
        auto-detected by Gemini; our own names are passed as vocabulary hints."""
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        body = {
            "contents": [{"parts": [{"inlineData": {
                "mimeType": "audio/wav",
                "data": base64.b64encode(_wav_bytes(pcm, sample_rate)).decode("ascii"),
            }}]}],
            "generationConfig": {"audioTranscriptionConfig": {
                "languageCodes": [],
                "customVocabulary": VOCABULARY,
            }},
        }
        return _text_of(self._post(self.transcribe_model, body))

    def chat(self, system_prompt: str, history: list) -> str:
        """Reply to the conversation so far. `history` is our usual list of
        {"role": "user"|"assistant", "content": str}, ending on a user turn."""
        contents = [
            {"role": "model" if m["role"] == "assistant" else "user",
             "parts": [{"text": m["content"]}]}
            for m in history
        ]
        body = {"systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents}
        text = _text_of(self._post(self.chat_model, body))
        if not text:
            raise GeminiError("Gemini returned no reply text (possibly blocked)")
        return text

    def speak(self, text: str) -> str:
        """Text to speech. Returns a base64 WAV, ready for the UI to play."""
        body = {
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": self.voice}},
            },
        }
        resp = self._post(self.tts_model, body, timeout=60)
        try:
            part = resp["candidates"][0]["content"]["parts"][0]["inlineData"]
            raw = base64.b64decode(part["data"])
        except (KeyError, IndexError, TypeError):
            raise GeminiError("Gemini returned no audio") from None
        if not raw.startswith(b"RIFF"):
            # Headerless 24 kHz mono 16-bit PCM: wrap it so the browser can play it.
            raw = _wav_bytes(raw, 24000)
        return base64.b64encode(raw).decode("ascii")

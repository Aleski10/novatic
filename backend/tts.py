"""
Text-to-speech using ElevenLabs.

PLAYBACK HAPPENS IN THE ELECTRON FRONTEND, NOT HERE.
-------------------------------------------------------------------------
We spent a full debugging round trying to get Python to play audio on this
machine directly — sounddevice/PortAudio (MME, WASAPI, device matching,
resampling, a jitter buffer) and then winsound (Beep worked, but
PlaySound/waveOut — the same underlying mixer stack PortAudio's MME layer
also uses — stayed silent even for a known-good system WAV file). Meanwhile
Chrome, running on the very same machine, plays audio (e.g. YouTube) with
no problem at all.

The frontend here is Electron, which is Chromium under the hood — the
exact same audio engine that's already proven to work. So instead of
fighting Python's Windows audio APIs, this module just generates the
speech and returns it as a base64 string; main.py sends that over the
existing UI websocket, and the frontend plays it with a plain HTML5
<audio> element.

This also means tts.py no longer needs sounddevice/winsound/scipy at all,
and is no longer Windows-specific.
"""
import base64

from elevenlabs.client import ElevenLabs


class TextToSpeech:
    def __init__(self, api_key: str | None, voice_id: str):
        self.enabled = bool(api_key)
        self.voice_id = voice_id
        if self.enabled:
            self.client = ElevenLabs(api_key=api_key)
            print("🔊 TTS ready — audio will be generated here and played by the Electron UI")

    def synthesize(self, text: str) -> str | None:
        """Generate speech for `text` and return it as a base64-encoded MP3
        string ready to hand to the frontend, or None if TTS is disabled or
        generation failed."""
        if not self.enabled:
            print(f"[TTS disabled — no ELEVENLABS_API_KEY set] NovaTIC would say:\n{text}\n")
            return None

        try:
            audio_chunks = self.client.text_to_speech.convert(
                voice_id=self.voice_id,
                model_id="eleven_turbo_v2_5",  # fast + expressive, good for live conversation
                text=text,
                output_format="mp3_44100_128",  # every browser/Electron can play this natively
            )
            audio_bytes = b"".join(chunk for chunk in audio_chunks if chunk)
            if not audio_bytes:
                print("⚠️  ElevenLabs returned no audio bytes for this reply.")
                return None
            return base64.b64encode(audio_bytes).decode("ascii")
        except Exception as e:
            print(f"⚠️  TTS generation failed: {e}")
            return None

"""
NovaTIC — main voice loop.

Flow: wait for "Hey iNovaTIC" -> listen -> transcribe -> ask Claude -> speak
reply -> repeat. Also broadcasts state ("idle"/"listening"/"thinking"/
"speaking") over a local websocket so the Electron front-end can animate
in sync.

Run with:  python main.py
"""
import asyncio
import base64
import io
import json
import math
import os
import re
import struct
import sys
import threading
import time
import wave

import anthropic
from dotenv import load_dotenv
import websockets

# Force UTF-8 output regardless of what console codepage this process
# inherits (Electron spawning us can hand us Windows' older cp1252 console,
# which crashes on the emoji used in several print() calls below). This is
# a backstop alongside PYTHONIOENCODING=utf-8 set by frontend/main.js.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from gemini_client import Gemini, GeminiError
from personality import SYSTEM_PROMPT, GEMINI_ADDENDUM
from stt import SpeechToText
from tts import TextToSpeech
from wake_word import get_listener

load_dotenv()

MAX_HISTORY_TURNS = 10  # keep conversations from growing unbounded
PLAYBACK_TIMEOUT = 60   # seconds — safety net in case the UI never reports "done"
FIRST_TURN_TIMEOUT = 8  # seconds to wait for a guest to start talking after the chime
FOLLOWUP_TIMEOUT = 8    # seconds to wait for a follow-up before ending the conversation
APOLOGY = "Sorry, I'm having trouble thinking right now. Please try again in a moment."

# Claude is told in the system prompt never to use markdown or emoji (since
# every reply is spoken aloud), but this is a defensive backstop in case it
# slips one in anyway — applied before the text ever reaches TTS, the on-
# screen subtitle, or the conversation history (so a stray format doesn't
# compound across turns as the model imitates its own past output).
_MARKDOWN_PATTERNS = [
    (re.compile(r"\*\*(.*?)\*\*"), r"\1"),                  # **bold**
    (re.compile(r"__(.*?)__"), r"\1"),                       # __bold__
    (re.compile(r"\*(.*?)\*"), r"\1"),                       # *italic*
    (re.compile(r"(?<!\w)_(.*?)_(?!\w)"), r"\1"),            # _italic_
    (re.compile(r"`{1,3}(.*?)`{1,3}", re.DOTALL), r"\1"),    # `code` / ```code```
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE), ""),    # # Headers
    (re.compile(r"^\s*[-*+]\s+", re.MULTILINE), ""),         # - bullet points
    (re.compile(r"^\s*\d+\.\s+", re.MULTILINE), ""),         # 1. numbered lists
]
_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001FAFF"  # symbols & pictographs, emoticons, transport, supplemental
    "\U00002600-\U000027BF"  # misc symbols & dingbats
    "\U0001F1E6-\U0001F1FF"  # regional indicators (flags)
    "\U00002190-\U000021FF"  # arrows (e.g. ➡️)
    "\U00002B00-\U00002BFF"  # misc symbols/arrows
    "\U0000FE0F"              # variation selector (emoji presentation)
    "]+",
    flags=re.UNICODE,
)


def clean_for_speech(text: str) -> str:
    """Strip markdown formatting and emoji so text is safe to both speak
    aloud and show as a plain on-screen subtitle."""
    cleaned = text
    for pattern, repl in _MARKDOWN_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = _EMOJI_PATTERN.sub("", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{2,}", "\n", cleaned)
    return cleaned.strip()


MOCK_REPLIES = [
    "Hey there! I'm NovaTIC, running in mock mode right now — no live Claude "
    "connection yet, but the whole pipeline around me is working perfectly.",
    "Nice to hear you loud and clear! Once the real brain is plugged in, "
    "I'll actually answer whatever you ask instead of saying this.",
    "Mock mode here — think of me as a stand-in stunt double for now. "
    "Wake word, listening, and speaking are all working great though!",
]
_mock_index = 0


def _generate_wake_chime_b64() -> str:
    """A short 'I heard you' chime, played the instant the wake word is
    detected. This is what actually fixes the 'my real question got
    clipped' problem: without it, there's zero pause between wake-word
    detection and the mic starting to record the guest's question, so a
    guest who says "Hey iNovaTIC, what's ..." as one continuous sentence
    (completely natural) gets the start of their real question lost in
    that gap. Waiting for this chime to finish before recording gives a
    clear, learnable cue: pause after the wake phrase, then ask.
    Generated with pure stdlib (wave + math) — no API cost, no extra
    dependency, computed once at import time since it never changes.
    """
    samplerate = 22050
    duration = 0.15
    freq = 880  # a clean, short "ding" — high A
    n_samples = int(samplerate * duration)
    frames = bytearray()
    for i in range(n_samples):
        t = i / samplerate
        fade = 1.0 - (i / n_samples)  # linear fade-out avoids an end-click
        sample = 0.35 * fade * math.sin(2 * math.pi * freq * t)
        frames += struct.pack("<h", int(sample * 32767))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(bytes(frames))
    return base64.b64encode(buf.getvalue()).decode("ascii")


WAKE_CHIME_B64 = _generate_wake_chime_b64()

# --- UI state broadcasting -------------------------------------------------

connected_ui_clients = set()
ui_loop: asyncio.AbstractEventLoop | None = None
playback_done = threading.Event()  # set when the frontend reports audio finished


async def _ui_handler(websocket):
    connected_ui_clients.add(websocket)
    try:
        async for raw in websocket:
            try:
                message = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if message.get("type") == "playback_done":
                playback_done.set()
    finally:
        connected_ui_clients.discard(websocket)


async def _broadcast(state: str, text: str = "", audio: str | None = None, audio_format: str = "mpeg"):
    if not connected_ui_clients:
        return
    payload = {"state": state, "text": text}
    if audio is not None:
        payload["audio"] = audio
        payload["audio_format"] = audio_format
    message = json.dumps(payload)
    await asyncio.gather(*(c.send(message) for c in connected_ui_clients), return_exceptions=True)


def set_state(state: str, text: str = "", audio: str | None = None, audio_format: str = "mpeg"):
    """Thread-safe call into the UI's asyncio event loop from the voice thread."""
    if ui_loop is None:
        return
    asyncio.run_coroutine_threadsafe(_broadcast(state, text, audio, audio_format), ui_loop)


def run_ui_server(port: int):
    global ui_loop
    ui_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(ui_loop)

    async def _serve():
        async with websockets.serve(_ui_handler, "localhost", port):
            await asyncio.Future()  # run forever

    ui_loop.run_until_complete(_serve())


# --- Voice loop --------------------------------------------------------------

def main():
    mock_mode = os.getenv("MOCK_CLAUDE") == "1"
    client = None if mock_mode else anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    stt = SpeechToText(model_size=os.getenv("WHISPER_MODEL_SIZE", "small"))
    tts = TextToSpeech(
        api_key=os.getenv("ELEVENLABS_API_KEY"),
        voice_id=os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"),
    )

    # Gemini handles languages the local pipeline can't (Hausa). Optional:
    # without GEMINI_API_KEY everything works as before, minus Hausa.
    gemini = Gemini.from_env()
    gemini_languages = {c.strip().lower()
                        for c in os.getenv("GEMINI_LANGUAGES", "ha").split(",") if c.strip()}

    ws_port = int(os.getenv("WS_PORT", "8765"))
    threading.Thread(target=run_ui_server, args=(ws_port,), daemon=True).start()
    print(f"NovaTIC UI bridge running on ws://localhost:{ws_port}")

    listener = get_listener()
    history = []

    if mock_mode:
        print("⚠️  MOCK_CLAUDE=1 — using canned replies instead of the real Claude API.")
    if gemini.enabled:
        print(f"🌍 Gemini enabled for: {', '.join(sorted(gemini_languages))} "
              f"(guest voice is sent to Google for those languages)")
    else:
        print("Gemini is off (no GEMINI_API_KEY): Hausa is not available.")
    print("NovaTIC is ready. Say \"Hey iNovaTIC\" to start a conversation.")
    set_state("idle")

    try:
        while True:
            listener.wait_for_wake_word()
            print("\n👂 Listening...")
            first_turn = True

            # One wake word opens a whole conversation: after each reply we
            # keep listening for a follow-up (no need to say "Hey iNovaTIC"
            # again). If the guest goes quiet, the session ends and we go
            # back to waiting for the wake word.
            while True:
                set_state("listening")

                # Chime on the first turn only, and wait for it to finish
                # BEFORE recording, so a guest who runs "Hey iNovaTIC, what
                # is..." together doesn't lose the start of their question.
                if first_turn and connected_ui_clients:
                    playback_done.clear()
                    set_state("listening", audio=WAKE_CHIME_B64, audio_format="wav")
                    playback_done.wait(timeout=5)  # short safety net, chime is ~0.15s

                heard = stt.listen_and_transcribe(
                    no_speech_timeout=FIRST_TURN_TIMEOUT if first_turn else FOLLOWUP_TIMEOUT
                )
                if heard.language is None:
                    break  # nobody spoke in time: end the session

                # Hausa can't be transcribed by local Whisper or spoken by
                # ElevenLabs, so when Whisper recognises it (GEMINI_LANGUAGES)
                # the whole turn (listen, reply, speak) goes to Gemini.
                use_gemini = gemini.enabled and heard.language in gemini_languages
                guest_text = heard.text
                transcribe_failed = False
                if use_gemini:
                    try:
                        guest_text = gemini.transcribe(heard.audio)
                    except GeminiError as e:
                        print(f"⚠️  Gemini transcription failed: {e}")
                        transcribe_failed, use_gemini = True, False
                if not guest_text and not transcribe_failed:
                    break  # nothing intelligible was said: end the session
                first_turn = False

                print(f"Guest: {guest_text or '(speech could not be transcribed)'}")
                set_state("thinking", guest_text)

                if transcribe_failed:
                    reply_text = APOLOGY
                else:
                    history.append({"role": "user", "content": guest_text})
                    history[:] = history[-MAX_HISTORY_TURNS * 2:]

                    if use_gemini:
                        try:
                            reply_text = gemini.chat(SYSTEM_PROMPT + GEMINI_ADDENDUM, history)
                        except GeminiError as e:
                            print(f"⚠️  Gemini request failed: {e}")
                            reply_text = APOLOGY
                            use_gemini = False  # speak the apology in the normal voice
                    elif mock_mode:
                        global _mock_index
                        reply_text = MOCK_REPLIES[_mock_index % len(MOCK_REPLIES)]
                        _mock_index += 1
                    else:
                        try:
                            response = client.messages.create(
                                model="claude-sonnet-4-6",
                                max_tokens=400,
                                system=SYSTEM_PROMPT,
                                messages=history,
                            )
                            reply_text = "".join(
                                block.text for block in response.content if block.type == "text"
                            ).strip()
                        except Exception as e:
                            # Network drop, API outage, quota... don't crash the kiosk.
                            print(f"⚠️  Claude request failed: {e}")
                            reply_text = APOLOGY
                reply_text = clean_for_speech(reply_text)
                if not transcribe_failed:
                    history.append({"role": "assistant", "content": reply_text})
                print(f"NovaTIC: {reply_text}")

                audio_b64, audio_fmt = None, "mpeg"
                if use_gemini:
                    try:
                        audio_b64, audio_fmt = gemini.speak(reply_text), "wav"
                    except GeminiError as e:
                        print(f"⚠️  Gemini speech failed: {e}")
                else:
                    audio_b64 = tts.synthesize(reply_text)
                if audio_b64 and connected_ui_clients:
                    playback_done.clear()
                    set_state("speaking", audio=audio_b64, audio_format=audio_fmt)
                    if not playback_done.wait(timeout=PLAYBACK_TIMEOUT):
                        print("⚠️  Timed out waiting for the UI to confirm playback finished.")
                elif audio_b64:
                    print("(No UI window connected — audio was generated but there's nothing to play it.)")
                else:
                    set_state("speaking")

                time.sleep(0.5)  # let the speaker's tail fade so the mic doesn't hear NovaTIC itself

            # Session over. Clear the history so the NEXT visitor doesn't
            # inherit the previous visitor's conversation as context.
            history.clear()
            set_state("idle")

    except KeyboardInterrupt:
        print("\nShutting down NovaTIC.")
    finally:
        listener.close()


if __name__ == "__main__":
    main()

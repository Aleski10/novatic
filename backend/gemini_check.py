"""
Checks that your Gemini key and model names work, step by step, and lets you
HEAR the Hausa voice. Run it once after adding GEMINI_API_KEY to .env, and
again whenever Hausa stops working:

    python gemini_check.py

It does a full round trip:
  1. speaks a Hausa sentence (text -> speech)  -> saves gemini_test.wav
  2. listens to that recording (speech -> text)
  3. asks Gemini a question in Hausa (chat)
"""
import io
import sys
import wave

import numpy as np
from dotenv import load_dotenv

from gemini_client import Gemini, GeminiError
from personality import GEMINI_ADDENDUM, SYSTEM_PROMPT

load_dotenv()
g = Gemini.from_env()
if not g.enabled:
    sys.exit("No GEMINI_API_KEY found. Add it to backend\\.env first.")

print(f"Models: chat={g.chat_model}  transcribe={g.transcribe_model}  tts={g.tts_model}  voice={g.voice}\n")
failed = False

SENTENCE = "Sannu, ina kwana? Barka da zuwa cibiyar iNovaTIC."  # "Hello, good morning? Welcome to the iNovaTIC centre."

print("1/3 Speech (text -> voice)...")
wav_b64 = None
try:
    import base64
    wav_b64 = g.speak(SENTENCE)
    raw = base64.b64decode(wav_b64)
    with open("gemini_test.wav", "wb") as f:
        f.write(raw)
    print(f"    OK - saved gemini_test.wav ({len(raw)//1024} KB). Double-click it to hear the Hausa voice.")
except GeminiError as e:
    failed = True
    print(f"    FAILED: {e}")

print("2/3 Transcription (voice -> text)...")
if wav_b64:
    try:
        with wave.open(io.BytesIO(raw), "rb") as wf:
            rate, frames = wf.getframerate(), wf.readframes(wf.getnframes())
        audio = np.frombuffer(frames, dtype="<i2").astype("float32") / 32768.0
        text = g.transcribe(audio, rate)
        print(f"    OK - heard: {text!r}")
    except GeminiError as e:
        failed = True
        print(f"    FAILED: {e}")
else:
    print("    skipped (step 1 failed)")

print("3/3 Conversation (Hausa reply)...")
try:
    reply = g.chat(SYSTEM_PROMPT + GEMINI_ADDENDUM,
                   [{"role": "user", "content": "Me ake koyarwa a nan?"}])  # "What is taught here?"
    print(f"    OK - reply: {reply}")
except GeminiError as e:
    failed = True
    print(f"    FAILED: {e}")

print("\n" + ("Some steps failed - see the messages above." if failed
              else "All three steps work. Hausa is ready."))

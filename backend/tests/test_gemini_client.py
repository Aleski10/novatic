import os
import base64, io, json, sys, urllib.error, wave
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import gemini_client as gc

sent = []
def fake_urlopen_factory(response_obj=None, error=None):
    class R:
        def __init__(s, o): s.o = o
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def read(s): return json.dumps(s.o).encode()
    def fake(req, timeout=None):
        sent.append({"url": req.full_url, "headers": dict(req.header_items()), "body": json.loads(req.data), "timeout": timeout})
        if error: raise error
        return R(response_obj)
    return fake

g = gc.Gemini("KEY123", "chat-m", "stt-m", "tts-m", "Kore")

# ---- transcribe ----------------------------------------------------------
audio = (np.sin(np.linspace(0, 200, 16000)) * 0.5).astype("float32")      # 1 s @ 16 kHz
gc.urllib.request.urlopen = fake_urlopen_factory({"candidates": [{"content": {"parts": [
    {"text": "hidden reasoning", "thought": True}, {"text": "Me ake koyarwa "}, {"text": "a nan?"}]}}]})
out = g.transcribe(audio)
r = sent[-1]
assert r["url"].endswith("/models/stt-m:generateContent"), r["url"]
assert r["headers"]["X-goog-api-key"] == "KEY123"
inline = r["body"]["contents"][0]["parts"][0]["inlineData"]
assert inline["mimeType"] == "audio/wav"
with wave.open(io.BytesIO(base64.b64decode(inline["data"]))) as wf:
    assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()) == (1, 2, 16000, 16000)
cfg = r["body"]["generationConfig"]["audioTranscriptionConfig"]
assert cfg["languageCodes"] == [] and "iNovaTIC" in cfg["customVocabulary"]
assert out == "Me ake koyarwa a nan?", out           # thought part skipped, parts joined
print("OK transcribe: request shape + WAV payload + vocabulary + thought-skipping")

# ---- chat ----------------------------------------------------------------
gc.urllib.request.urlopen = fake_urlopen_factory({"candidates": [{"content": {"parts": [{"text": "Sannu! Muna koyar da robotics."}]}}]})
hist = [{"role": "user", "content": "Sannu"}, {"role": "assistant", "content": "Hi!"}, {"role": "user", "content": "Me ake koyarwa?"}]
assert g.chat("SYS", hist) == "Sannu! Muna koyar da robotics."
b = sent[-1]["body"]
assert b["systemInstruction"]["parts"][0]["text"] == "SYS"
assert [c["role"] for c in b["contents"]] == ["user", "model", "user"], b["contents"]
print("OK chat: systemInstruction + assistant->model role mapping")

gc.urllib.request.urlopen = fake_urlopen_factory({"candidates": [{"finishReason": "SAFETY"}]})
try: g.chat("S", hist); raise SystemExit("should have raised")
except gc.GeminiError as e: print("OK chat: blocked/empty reply ->", e)

# ---- speak ---------------------------------------------------------------
def wav(n=2400):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes(b"\x01\x00" * n)
    return buf.getvalue()
gc.urllib.request.urlopen = fake_urlopen_factory({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav()).decode()}}]}}]})
res = base64.b64decode(g.speak("Sannu"))
assert res.startswith(b"RIFF") and res == wav()
b = sent[-1]["body"]["generationConfig"]
assert b["responseModalities"] == ["AUDIO"] and b["speechConfig"]["voiceConfig"]["voice"] == "Kore"
print("OK speak: request config + WAV passthrough")

pcm = b"\x05\x00" * 2400
gc.urllib.request.urlopen = fake_urlopen_factory({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
res = base64.b64decode(g.speak("Sannu"))
with wave.open(io.BytesIO(res)) as wf:
    assert (wf.getframerate(), wf.getnframes()) == (24000, 2400)
print("OK speak: raw PCM gets wrapped into a playable WAV")

# ---- errors --------------------------------------------------------------
class FakeHTTPError(urllib.error.HTTPError):
    def __init__(s, code): super().__init__("u", code, "m", {}, io.BytesIO(b'{"error":"x"}'))
for code, frag in [(404, "model name not found"), (401, "API key rejected"), (429, "quota")]:
    gc.urllib.request.urlopen = fake_urlopen_factory(error=FakeHTTPError(code))
    try: g.speak("x"); raise SystemExit("no raise")
    except gc.GeminiError as e: assert frag in str(e), e
gc.urllib.request.urlopen = fake_urlopen_factory(error=urllib.error.URLError("no route"))
try: g.speak("x"); raise SystemExit("no raise")
except gc.GeminiError as e: assert "network error" in str(e)
print("OK errors: 404/401/429 hints and network failure all become GeminiError")

import os
os.environ.pop("GEMINI_API_KEY", None)
assert not gc.Gemini.from_env().enabled
os.environ["GEMINI_API_KEY"] = "  k  "
assert gc.Gemini.from_env().enabled and gc.Gemini.from_env().api_key == "k"
print("OK from_env: disabled without a key, trims whitespace")
print("\nGEMINI CLIENT: ALL TESTS PASSED")

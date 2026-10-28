"""stt.py: speech is captured after a pause, silence times out, and the
detected language + audio are returned (needed to hand Hausa to Gemini).
Uses a simulated microphone, so it needs no audio hardware."""
import os, sys, types
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

fake_sd = types.ModuleType("sounddevice"); fake_fw = types.ModuleType("faster_whisper")
class _WM:
    def __init__(self, *a, **k): pass
fake_fw.WhisperModel = _WM
sys.modules["sounddevice"] = fake_sd; sys.modules["faster_whisper"] = fake_fw
import stt

B = stt.BLOCK
def stream(script):
    seq = []
    for secs, amp in script: seq += [amp] * int(secs * stt.SAMPLE_RATE / B)
    class S:
        def __init__(s, *a, **k): s.i = 0
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def read(s, n):
            amp = seq[s.i] if s.i < len(seq) else 0.0; s.i += 1
            return (np.full((n, 1), amp, dtype="float32"), False)
    return S

class Seg:
    def __init__(s, t): s.text = t
class Model:
    def __init__(s, text, lang, prob): s.r = (text, lang, prob)
    def transcribe(s, audio, **kw):
        assert kw["language"] is None            # auto-detect, never forced to English
        return [Seg(s.r[0])], types.SimpleNamespace(language=s.r[1], language_probability=s.r[2])

def make(text, lang, prob):
    o = stt.SpeechToText.__new__(stt.SpeechToText); o.device = None; o.model = Model(text, lang, prob); return o

def record(script, timeout=8):
    fake_sd.InputStream = stream(script)
    o = stt.SpeechToText.__new__(stt.SpeechToText); o.device = None
    audio, heard = o.record_until_silence(timeout)
    return round(len(audio) / stt.SAMPLE_RATE, 1), heard

# Recording waits through a pause before the guest starts (the original bug)
secs, heard = record([(3.0, 0.0), (2.0, 0.05), (5.0, 0.0)])
assert heard and secs >= 5.0
# Nobody speaks: times out instead of hanging
secs, heard = record([(20.0, 0.0)], timeout=8)
assert not heard and 7.5 <= secs <= 9.0
print("OK recording: waits through a pause, times out on silence")

fake_sd.InputStream = stream([(1.0, 0.05), (3.0, 0.0)])
h = make("garbled", "ha", 0.62).listen_and_transcribe()
assert (h.text, h.language) == ("garbled", "ha") and h.audio is not None
fake_sd.InputStream = stream([(20.0, 0.0)])
h = make("x", "en", 0.9).listen_and_transcribe(no_speech_timeout=2)
assert h.language is None and h.text == "" and h.audio is None
fake_sd.InputStream = stream([(1.0, 0.05), (3.0, 0.0)])
h = make("Thank you for watching", "ha", 0.5).listen_and_transcribe()
assert h.text == "" and h.language == "ha"
print("OK result: language + audio returned; silence -> language None; hallucination blanked")
print("\nSTT: ALL TESTS PASSED")

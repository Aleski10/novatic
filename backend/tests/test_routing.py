import os
import sys, types, os
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.pop("MOCK_CLAUDE", None)

def stub(name, **a):
    m = types.ModuleType(name); [setattr(m, k, v) for k, v in a.items()]; sys.modules[name] = m; return m

claude_calls = []
class FakeClaude:
    class messages:
        @staticmethod
        def create(**k):
            claude_calls.append(k["messages"][-1]["content"])
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="**Hello** from Claude 😀")])
stub("anthropic", Anthropic=lambda: FakeClaude())
stub("dotenv", load_dotenv=lambda: None); stub("websockets")
stub("sounddevice"); stub("faster_whisper", WhisperModel=object)

import stt as real_stt
Heard = real_stt.Heard
AUDIO = np.zeros(16000, dtype="float32")

class FakeTTS:
    spoken = []
    def __init__(self, **k): pass
    def synthesize(self, t): FakeTTS.spoken.append(t); return "MP3B64"
stub("tts", TextToSpeech=FakeTTS)

class FakeListener:
    def __init__(self): self.n = 0
    def wait_for_wake_word(self):
        self.n += 1
        if self.n > 1: raise KeyboardInterrupt
    def close(self): pass
stub("wake_word", get_listener=lambda: FakeListener())

import main
main.time.sleep = lambda s: None
main.threading.Thread = lambda *a, **k: types.SimpleNamespace(start=lambda: None)
main.connected_ui_clients.add(object())          # pretend the Electron window is connected
main.playback_done.wait = lambda timeout=None: True
states = []
main.set_state = lambda state, text="", audio=None, audio_format="mpeg": states.append((state, audio, audio_format))

class FakeGemini:
    enabled = True
    def __init__(self, fail=None): self.fail = fail; self.calls = []
    def transcribe(self, audio):
        self.calls.append("transcribe")
        if self.fail == "transcribe": raise main.GeminiError("net down")
        return "Me ake koyarwa a nan?"
    def chat(self, system, history):
        self.calls.append("chat"); self.system = system; self.history = list(history)
        if self.fail == "chat": raise main.GeminiError("quota")
        return "Muna koyar da robotics da AI."
    def speak(self, text):
        self.calls.append("speak")
        if self.fail == "speak": raise main.GeminiError("tts down")
        return "WAVB64"

def run(turns, gem):
    claude_calls.clear(); FakeTTS.spoken.clear(); states.clear()
    class STT:
        def __init__(s, model_size="small"): s.q = list(turns)
        def listen_and_transcribe(s, no_speech_timeout=8): return s.q.pop(0)
    main.SpeechToText = STT
    main.Gemini = types.SimpleNamespace(from_env=lambda: gem)
    main.main()
    return [s for s in states if s[0] == "speaking"]

EN = Heard("what do you teach", "en", 0.95, AUDIO)
HA = Heard("junk whisper garbage", "ha", 0.6, AUDIO)
NONE = Heard()

# 1. Mixed session: English -> Hausa -> English -> silence
g = FakeGemini()
sp = run([EN, HA, EN, NONE], g)
assert claude_calls == ["what do you teach", "what do you teach"], claude_calls   # Claude only for English turns
assert g.calls == ["transcribe", "chat", "speak"], g.calls                         # Gemini only for the Hausa turn
assert [(a, f) for _, a, f in sp] == [("MP3B64", "mpeg"), ("WAVB64", "wav"), ("MP3B64", "mpeg")], sp
assert "HAUSA" not in g.system and "LANGUAGE FOR THIS TURN" in g.system and "iNovaTIC" in g.system
roles = [m["role"] for m in g.history]
assert roles == ["user", "assistant", "user"], roles                     # shared history: EN turn, then the Hausa question
assert g.history[-1]["content"] == "Me ake koyarwa a nan?"               # Gemini's transcript, NOT Whisper's garbage
assert "junk whisper garbage" not in str(g.history)
assert FakeTTS.spoken == ["Hello from Claude", "Hello from Claude"]      # markdown/emoji stripped, ElevenLabs only for EN
print("OK 1: mixed EN/HA/EN session routes each turn correctly, shares history, uses Gemini's transcript")

# 2. Gemini not configured: Hausa falls back to the old local path instead of breaking
class Off(FakeGemini): enabled = False
g = Off()
sp = run([HA, NONE], g)
assert g.calls == [] and claude_calls == ["junk whisper garbage"]
print("OK 2: no GEMINI_API_KEY -> Hausa is simply not routed, nothing crashes")

# 3. Gemini transcription fails (network): apology, spoken in the normal voice, no junk in history
g = FakeGemini(fail="transcribe")
sp = run([HA, NONE], g)
assert FakeTTS.spoken == [main.APOLOGY] and claude_calls == [] and g.calls == ["transcribe"]
print("OK 3: Gemini listen failure -> polite apology, session continues")

# 4. Gemini chat fails: apology in normal voice
g = FakeGemini(fail="chat")
sp = run([HA, NONE], g)
assert FakeTTS.spoken == [main.APOLOGY] and "speak" not in g.calls
print("OK 4: Gemini reply failure -> apology via ElevenLabs")

# 5. Gemini speech fails: no crash, no audio, session ends cleanly
g = FakeGemini(fail="speak")
sp = run([HA, NONE], g)
assert sp == [("speaking", None, "mpeg")] and FakeTTS.spoken == []
print("OK 5: Gemini voice failure -> no crash (reply is printed, nothing mispronounced by ElevenLabs)")

# 6. Whisper hears nothing intelligible in EN (hallucination filtered -> empty text) ends session
sp = run([Heard("", "en", 0.5, AUDIO)], FakeGemini())
assert claude_calls == [] and sp == []
print("OK 6: empty English transcript ends the session without calling anything")
print("\nROUTING: ALL TESTS PASSED")

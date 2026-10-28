# Development notes

A record of the problems hit while building NovaTIC, what was tried, what worked, and what was and wasn't verified. It exists so that the next person to maintain this (or the next person to hit the same Windows audio problem) doesn't start from zero.

## 1. Audio: from choppy, to silent, to "play it in the browser"

**Symptom.** The first version played speech from Python (`sounddevice` / PortAudio). It was choppy.

**What was tried, in order**

| Attempt | Result |
|---|---|
| Stream the audio in small chunks with a jitter buffer instead of one big `sd.play()` | Not the cause, but a sound change |
| Resample to the device's native rate (the WASAPI device rejected 24 kHz outright: `Invalid sample rate`) | Fixed a real bug, still no sound |
| Prefer the stereo WASAPI device over the 6-channel MME default, always output stereo | Clean run, **no errors, no sound** |
| Standalone test tone via `check_speaker.py` | Silent, no error |
| `winsound.Beep()` | **Audible** |
| `winsound.PlaySound()` with generated audio, then with Windows' own `chimes.wav` | **Silent** |
| YouTube in Chrome on the same machine | Plays fine |

**The insight.** `Beep()` uses a different, simpler path than `PlaySound()` and PortAudio, which share Windows' multimedia stack. Everything built on that stack was silent on this laptop (a Conexant audio chipset), yet the browser played sound normally. The exact root cause was never pinned down; what mattered was that Chromium's audio path worked.

**The fix.** The frontend is already Electron, i.e. Chromium. The backend now generates the speech and sends it over the existing WebSocket; the UI plays it with an HTML5 `<audio>` element and reports back when finished. It worked immediately and is more portable, because it no longer depends on any Windows audio API being healthy.

**Lessons.** Isolate the layer (code, library, OS API, driver, hardware) with the simplest possible primitive at each level. And if something else on the same machine already does what you need, reuse that path.

## 2. The wake word

"iNovaTIC" is an invented word, which turned out to be the hardest part of the whole project.

- **Model size.** `tiny` mangled it; `base` was noticeably closer (it produced "herinovati" for a real attempt) and is still fast enough on CPU.
- **Hallucinations.** Whisper invents plausible sentences from near-silence ("you're right.", "fighting!"). The silence gate uses **RMS (average energy)**, not the peak, so a brief click can't pass as speech.
- **Look at what the model actually hears.** `DEBUG_WAKE_WORD=1` prints every transcript. Observed mishearings ("herinovati", "neurotic", "hey, nobody") were added to `WAKE_PHRASES` from evidence rather than guesswork.
- **Strict phrase vs. any greeting.** A strict-phrase-only trigger was tried (on request) and failed in real use, so a greeting fallback (`hey`, `hello`, ...) was restored. Trade-off: recall over precision; someone greeting a friend nearby can wake it. A dedicated wake-word engine is the proper long-term fix.
- **Timing race.** The original code started recording the question the instant the wake word fired, so a visitor saying "Hey iNovaTIC, what is..." in one breath lost the start of the question. Fix: play a chime and wait for it to finish before recording, which also gives visitors a clear cue.

## 3. Recording the question

A bug found by reading the log, not the code: the recorder's comment said "only stop once we've heard speech", but the code only checked that enough *time* had passed. A visitor who paused 1.2 s after the chime produced an empty recording, then a phantom `Guest: You`. The recorder now waits for speech to begin (with an 8 s timeout) and only then watches for the end of speech.

Related changes: the VAD filter and a filter for known hallucinated phrases; follow-up listening without the wake word (visitors naturally ask a second question); and clearing history between visitors.

The recorder was tested with a **simulated microphone**, including the "pause, then speak" case that broke before.

## 4. Windows gotchas worth remembering

| Problem | Cause | Fix |
|---|---|---|
| `.ps1` script failed with "string is missing the terminator" | Windows PowerShell 5.1 misreads UTF-8 em-dashes in scripts without a BOM | Keep `.ps1` files ASCII-only |
| Backend crashed on its first `print()` when launched by Electron | The inherited console used `cp1252`, which can't encode emoji | `PYTHONIOENCODING=utf-8` when spawning, plus `reconfigure()` inside Python |
| Setup script "not recognized" | The delivered zip had an extra wrapper folder that didn't match the real layout | Ship a layout identical to the repo root |
| venv / `node_modules` can't be copied between PCs | Absolute paths and native binaries | Rebuild them with `setup.ps1`; they are git-ignored |
| Files locked while running | OneDrive syncing Desktop/Documents | Install in `C:\NovaTIC` |

## 5. The 3D face

- **Three.js r149, classic global build, vendored.** Works offline, needs no bundler, and avoids ES-module/`file://` problems in Electron. Everything is procedural geometry; there are no model or texture files.
- **Lip-sync is decoupled from playback** (see [ARCHITECTURE.md](ARCHITECTURE.md#6-the-face)). Audio plays normally; a separate offline decode produces the loudness envelope. Given how much trouble audio had caused, the playback path was deliberately left untouched.
- **Graceful fallback.** No WebGL means the old CSS orb, not a blank screen.
- **Verified visually.** The page was run in the real Electron 32 under a virtual display with software WebGL and screenshotted in every state, in landscape and portrait, and with WebGL disabled. This caught real defects that code review would not: stray specular highlights that looked like a third eye, a dark patch between the eyes (the curved visor was depth-clipping the eye glows), and the halo rings overlapping the title.

## 6. Languages

**Approach.** Asked which languages were wanted, then checked *measured accuracy*, not whether a language is "listed as supported".

Snapshot of what was found (October 2026; re-check before relying on it). Figures are word error rates on natural, code-switched Nigerian speech from an independent benchmark, using ElevenLabs' cloud speech recognition: Pidgin about 28%, Hausa about 33%, Igbo about 46%, Yoruba about 90%. Standard Whisper's Hausa was far worse still. Turkish and English were solid.

**Decision.** Ship English and Turkish first. Promising languages that are wrong a third to a half of the time would make a worse impression on visitors than not offering them.

**A correction made along the way.** An early statement that Whisper "doesn't support" Hausa and Yoruba was imprecise: it has language tags for both (not Igbo), but transcribes them uselessly. That matters, because the *tag* is still useful for **detecting** Hausa.

**Hausa via Gemini.** Google's documentation (October 2026) lists Hausa for Gemini 3.5 Transcribe and for Gemini TTS (which also lists Igbo, but Igbo can't be transcribed, so it can't hold an Igbo conversation). Design: Whisper detects `ha`, then Gemini handles that whole turn. Choices made: route on Whisper's language tag; keep the shared history; use Gemini's transcript, not Whisper's garbage; apologise rather than mispronounce Hausa with an English voice if Gemini's voice fails.

**Privacy.** This is the one place visitor audio leaves the PC, so it is optional, off without an API key, and called out in the setup guide.

## 7. What was verified, and what wasn't

| Verified | How |
|---|---|
| Audio, wake word, conversation flow, 3D face, restart behaviour on real hardware | Hands-on testing during development |
| Recording logic, language routing, all failure paths | Automated tests with a simulated microphone and mocked services (`backend/tests/`) |
| UI in every state, both orientations, WebGL fallback | Rendered in real Electron and screenshotted |
| Backend auto-restart with backoff | Run with a deliberately crashing fake backend |

| **Not** verified | Note |
|---|---|
| The **live Gemini API** | Built from the documentation; the sandbox it was written in could not reach Google. `gemini_check.py` exists to confirm it on the real machine, and model names are configurable. |
| Hausa accuracy and Whisper's reliability at detecting Hausa | Needs a native speaker |
| Long unattended runs on the centre PC | Do a soak test before relying on it |
| Behaviour with real visitors in a noisy room | Wake-word accuracy is the main unknown |

## 8. Lessons learned

1. Log what the model actually hears before tuning anything.
2. Isolate layers with the simplest possible primitive; and reuse a path that already works.
3. Check measured accuracy, not "supported" lists, before promising a feature.
4. Read the failure logs closely; two of the worst bugs (recording, timing) were visible in the output long before they were understood.
5. Test with simulated inputs (microphone, network, WebGL off) so failure paths are exercised on purpose.
6. For an unattended kiosk, recovery matters as much as features: restarts, graceful API failures, and per-visitor state reset.

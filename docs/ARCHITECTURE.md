# Architecture

How NovaTIC works end to end. For installation see [SETUP.md](../SETUP.md); for why things are the way they are, see [DEVELOPMENT_NOTES.md](DEVELOPMENT_NOTES.md).

## 1. Two processes, one WebSocket

```
 Electron window (frontend/)                        Python backend (backend/)
 ┌──────────────────────────────┐   state + audio   ┌────────────────────────────┐
 │ 3D face (Three.js)           │ <──────────────── │ wake word -> record -> STT │
 │ plays ALL audio (Chromium)   │                   │ -> Claude / Gemini -> TTS  │
 │ lip-sync from the audio      │ ────────────────> │ conversation + sessions    │
 └──────────────────────────────┘   playback_done   └────────────────────────────┘
              ws://localhost:8765
```

- Electron's main process (`frontend/main.js`) **starts the backend itself** (`python main.py` in development; a bundled exe in a packaged build, see `backend/BUILD.md`), so only one program is launched.
- If the backend exits unexpectedly, Electron restarts it. The delay grows with repeated quick crashes (`3s x (n+1)`, capped at 30 s; a run longer than 60 s resets the count), so a permanent fault such as a wrong API key doesn't spin the CPU.
- The UI reconnects to the WebSocket every 1.5 s, so start order doesn't matter.

### WebSocket messages

Backend to UI (JSON):

| Field | Meaning |
|---|---|
| `state` | `idle`, `listening`, `thinking` or `speaking` |
| `text` | Caption. Only shown for `thinking` (what the visitor said) |
| `audio` | Optional base64 audio to play |
| `audio_format` | `mpeg` (ElevenLabs replies) or `wav` (chime, Gemini replies) |

UI to backend: `{"type": "playback_done"}` when a clip finishes (or fails to play), so the backend never waits forever. The backend also has a 60 s safety timeout.

## 2. Conversation lifecycle

```
idle ──(wake phrase)──> listening ──(chime plays, 1st turn only)──> record question
                                                                         │
        ┌────────────────────────────────────────────────────────────────┘
        v
   thinking ──> speaking ──> listen for a follow-up (8 s) ──┬─ speech: next turn
                                                            └─ silence: end session
                                                                  │
                                              clear history, back to idle
```

- **One wake word opens a whole conversation.** Follow-ups need no wake phrase.
- **The chime** plays before the first question is recorded and the backend waits for it to finish. Without that gap, a visitor who runs "Hey iNovaTIC, what is..." together loses the start of the question.
- **History is cleared when a session ends** so the next visitor doesn't inherit the previous visitor's context. Within a session, the last 10 turns are kept.
- After each reply there is a 0.5 s pause so the microphone doesn't pick up the tail of NovaTIC's own voice.

## 3. Wake word (`backend/wake_word.py`)

A speech model, not a dedicated wake-word engine:

1. Record 2.5 s chunks (with 1 s overlap so a phrase on a boundary isn't missed).
2. Skip chunks that are near-silent (RMS < 0.012). This also prevents Whisper "hallucinating" sentences out of noise.
3. Transcribe with Whisper `base`, language auto-detected.
4. Trigger if the text contains a phrase in `WAKE_PHRASES` (including observed mishearings such as "herinovati", "neurotic"), **or** starts with a greeting in `GREETING_STARTS` (`hey`, `hi`, `hello`, `hallo`, `merhaba`, `selam`, `sannu`).

The greeting fallback exists because "iNovaTIC" is an invented word that small models rarely transcribe consistently. The cost is that a visitor greeting a friend nearby can wake it. Because chunks are 2.5 s and transcription takes about a second, the chime arrives roughly 3 s after the phrase.

## 4. Speech to text (`backend/stt.py`)

- Records 16 kHz mono in 1024-sample blocks.
- **Waits for speech to start** (up to 8 s), then stops after 1.2 s of silence, or at 20 s total. "Speech" means block RMS above `STT_SILENCE_THRESHOLD` (default 0.01).
- Transcribes with Whisper `small` (configurable), `language=None` for auto-detection, Silero VAD filtering on, and a short `VOCAB_PROMPT` (bare proper nouns such as "iNovaTIC") so the invented name is spelled correctly.
- Filters known hallucinated phrases ("you", "thanks for watching"...).
- Returns a `Heard` object: `text`, detected `language`, `probability`, and the recorded `audio`. `language is None` means nobody spoke and the session ends.

## 5. Routing and the brain (`backend/main.py`)

```
heard.language in GEMINI_LANGUAGES (default "ha") and GEMINI_API_KEY set ?
   yes -> Gemini path : gemini.transcribe(audio) -> gemini.chat(...) -> gemini.speak(...)   (WAV)
   no  -> local path  : Whisper text -> Claude -> ElevenLabs                               (MP3)
```

- **Claude path:** `claude-sonnet-4-6`, `max_tokens=400`, system prompt from `personality.py` (personality, spoken-output rules, boundaries, language behaviour, plus `knowledge_base.md`).
- **Gemini path:** the same system prompt plus a short addendum (`GEMINI_ADDENDUM`). Gemini's transcript, not Whisper's, is what enters the shared history, so a visitor can switch between English and Hausa mid-conversation.
- **Spoken-output hygiene:** replies are stripped of markdown and emoji (`clean_for_speech`) before being spoken, shown, or stored.
- `gemini_client.py` uses only `urllib`; model names come from `.env` because Google renames them often.

## 6. The face (`frontend/face.js`, `renderer.js`)

Three.js r149 (the classic global build, vendored in `frontend/vendor/`) so it runs offline and without a bundler.

| State | Look |
|---|---|
| idle | cyan, calm smile, slow ambient motion |
| listening | brighter cyan, eyes wide, leans toward the visitor |
| thinking | amber, eyes narrowed and scanning, rings spinning fast |
| speaking | cyan, LED mouth driven by the voice loudness |

**Lip-sync** is decoupled from playback on purpose. The audio plays through a normal `<audio>` element. Separately, a copy is decoded with an `OfflineAudioContext` (which never touches the speakers) into a loudness envelope (one sample per 40 ms); each animation frame reads the envelope at `audio.currentTime`. If decoding fails, the mouth uses a generic talking motion. The proven playback path is never at risk.

If WebGL can't start, `window.NovaFace` stays `null` and the original CSS orb remains visible.

## 7. Failure behaviour

| Failure | What happens |
|---|---|
| Claude unreachable or errors | Spoken apology; the kiosk keeps running |
| Gemini listen or reply fails | Same apology, spoken with the normal voice |
| Gemini voice fails | Reply is printed; nothing is spoken (ElevenLabs would mispronounce Hausa) |
| Backend process crashes | Electron restarts it, with backoff |
| UI never confirms playback | Backend continues after 60 s |
| No `GEMINI_API_KEY` | Hausa is simply not routed; everything else works |
| WebGL unavailable | 2D orb instead of the 3D face |

## 8. Data boundaries

| Data | English / Turkish | Hausa |
|---|---|---|
| Visitor audio | stays on the PC | **uploaded to Google** |
| Visitor text | sent to Anthropic, reply text to ElevenLabs | sent to Google |
| Secrets | `backend/.env` only, git-ignored | same |

## 9. Constants at a glance

| Constant | Value | File |
|---|---|---|
| Wake chunk / overlap | 2.5 s / 1.0 s | `wake_word.py` |
| Wake silence gate (RMS) | 0.012 | `wake_word.py` |
| Speech threshold (RMS) | 0.01 (`STT_SILENCE_THRESHOLD`) | `stt.py` |
| End-of-speech silence | 1.2 s | `stt.py` |
| Max utterance | 20 s | `stt.py` |
| Wait for first / follow-up speech | 8 s / 8 s | `main.py` |
| History kept | 10 turns | `main.py` |
| Playback safety timeout | 60 s | `main.py` |
| Lip-sync resolution | 40 ms | `renderer.js` |

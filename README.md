# NovaTIC

**A voice-interactive AI assistant with a 3D robot face, built as a walk-up kiosk for iNovaTIC Centre (STEM, Robotics, AI and VR education, Wuse 2, Abuja).**

A visitor says *"Hey iNovaTIC"*, hears a chime, asks a question out loud, and gets a spoken answer while an animated robot face reacts in real time and lip-syncs to the voice. It understands English and Turkish locally, and hands Hausa to Gemini.

<p align="center">
  <img src="docs/images/face-states.png" alt="NovaTIC's four states: idle, listening, thinking, speaking" width="640">
</p>

<p align="center"><sub>Idle, listening, thinking and speaking. Rendered from the real UI.</sub></p>

## Features

- **Hands-free conversation.** Wake phrase, then natural back-and-forth. One wake word opens a whole conversation; it keeps listening for follow-ups and ends the session when the visitor goes quiet.
- **3D reactive robot face** (Three.js) in the centre's navy and cyan. The mouth moves with the loudness of the real voice audio. If a PC can't run WebGL, it falls back to a 2D orb.
- **English and Turkish** auto-detected per utterance. **Hausa** via Gemini (see [Languages](#languages)).
- **Editable knowledge.** Everything NovaTIC knows about the centre lives in one plain text file, `backend/knowledge_base.md`. No code changes to update it.
- **Built for unattended use.** Auto-restarts if the backend crashes, survives API outages with a polite fallback, resets conversation history between visitors, and starts on boot.
- **Mostly local.** Wake word and speech recognition run on the kiosk PC (no per-use cost). Only text goes to the cloud for English and Turkish.

## How it works

```mermaid
flowchart LR
    W["Wake word<br/>Whisper base, local"] --> S["Speech to text<br/>Whisper small, local"]
    S -->|"English / Turkish"| C["Claude<br/>reply"]
    C --> E["ElevenLabs<br/>voice"]
    S -->|"Hausa detected"| G["Gemini<br/>listen, reply, speak"]
    E --> U["Electron UI<br/>plays audio + 3D face"]
    G --> U
```

Two processes run on one PC:

| Part | Tech | Job |
|---|---|---|
| **Backend** (`backend/`) | Python | Wake word, recording, transcription, calling the AI services, conversation state |
| **Frontend** (`frontend/`) | Electron + Three.js | Fullscreen kiosk window, 3D face, **plays all audio** |

They talk over a local WebSocket (`ws://localhost:8765`). The backend sends the state (`idle`, `listening`, `thinking`, `speaking`) plus the spoken reply as base64 audio; the UI plays it and replies `playback_done` so the backend knows when it is safe to listen again. Details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

> **Why does the UI play the audio instead of Python?** On the original development laptop, Python audio libraries (PortAudio, `winsound`) were silent or choppy because of a driver problem, while Chromium played sound fine. Moving playback into Electron fixed it and is more robust on any machine. The full story is in [docs/DEVELOPMENT_NOTES.md](docs/DEVELOPMENT_NOTES.md).

## Languages

| Language | Status | How |
|---|---|---|
| English | Reliable | Local Whisper, Claude, ElevenLabs |
| Turkish | Reliable | Local Whisper, Claude, ElevenLabs |
| Hausa | **Experimental** | Whisper detects it, Gemini transcribes, replies and speaks |
| Yoruba, Igbo, Nigerian Pidgin | Not supported | No speech recognition accurate enough for public use yet |

Hausa support was built from Google's documentation and tested with mocked connections; verify it with `python backend/gemini_check.py` and a native speaker before relying on it. **For Hausa turns only, the visitor's recorded voice is uploaded to Google.** English and Turkish turns never upload audio.

## Requirements

- Windows 10/11 PC with a microphone and speakers (an external USB microphone is strongly recommended)
- Python 3.10+ (developed on 3.14) and Node.js LTS
- Internet connection
- API keys: [Anthropic](https://console.anthropic.com) and [ElevenLabs](https://elevenlabs.io) (required); [Google Gemini](https://aistudio.google.com/apikey) (optional, for Hausa)

## Quick start

```powershell
git clone https://github.com/Aleski10/novatic.git
cd novatic

# one-time setup: creates the Python venv, installs everything, creates backend\.env
powershell -ExecutionPolicy Bypass -File .\setup.ps1

# put your API keys in backend\.env, then:
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first launch downloads the speech models (a few hundred MB). Wait for `NovaTIC is ready`, then say **"Hey iNovaTIC"**, wait for the chime, and ask a question.

Installing it on a dedicated kiosk PC (auto-start on boot, no sleep, audio checks): see **[SETUP.md](SETUP.md)**.

## Configuration

Copy `backend/.env.example` to `backend/.env` (done automatically by `setup.ps1`). Never commit `.env`; it is already in `.gitignore`.

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude, the conversation brain | required |
| `ELEVENLABS_API_KEY` | The spoken voice for English and Turkish | required |
| `ELEVENLABS_VOICE_ID` | Which ElevenLabs voice | Rachel |
| `GEMINI_API_KEY` | Enables Hausa | off |
| `GEMINI_LANGUAGES` | Language codes handed to Gemini | `ha` |
| `GEMINI_CHAT_MODEL`, `GEMINI_TRANSCRIBE_MODEL`, `GEMINI_TTS_MODEL`, `GEMINI_VOICE` | Gemini model names and voice (Google renames models often) | see `.env.example` |
| `INPUT_DEVICE` | Pin a microphone by index or name (`check_mic.py` lists them) | Windows default |
| `WHISPER_MODEL_SIZE` | Speech recognition size: `tiny`, `base`, `small`, `medium` | `small` |
| `STT_SILENCE_THRESHOLD` | How loud counts as speech. Lower it for quiet mics | `0.01` |
| `WS_PORT` | Local backend/UI port | `8765` |
| `DEBUG_WAKE_WORD` | `1` prints what the wake-word listener hears and the detected language | off |
| `MOCK_CLAUDE` | `1` uses canned replies (test the audio/UI without spending credits) | off |
| `SKIP_WAKE_WORD` | `1` starts a conversation with the Enter key instead | off |

## Customising

- **What NovaTIC knows:** edit `backend/knowledge_base.md`, save, restart. Fill in real hours, prices and contact details; until then it is told to defer to staff rather than guess.
- **Personality and rules:** `backend/personality.py` (tone, boundaries, language behaviour, spoken-output rules).
- **Wake phrases:** `WAKE_PHRASES` and `GREETING_STARTS` in `backend/wake_word.py`. Run with `DEBUG_WAKE_WORD=1` and add any consistent mishearings you see.
- **Names Whisper keeps misspelling:** `VOCAB_PROMPT` in `backend/stt.py`.
- **The face:** colours and expressions per state are in `frontend/face.js` (`STATES`).

## Project structure

```
novatic/
├── backend/
│   ├── main.py              # conversation loop, sessions, routing, WebSocket bridge
│   ├── wake_word.py         # wake-phrase listener (Whisper base)
│   ├── stt.py               # recording + transcription (Whisper small)
│   ├── tts.py               # ElevenLabs speech (returns base64 MP3)
│   ├── gemini_client.py     # Gemini transcribe / chat / speak (stdlib only)
│   ├── personality.py       # system prompt (+ loads knowledge_base.md)
│   ├── knowledge_base.md    # what NovaTIC knows about the centre
│   ├── gemini_check.py      # tests your Gemini key and plays the Hausa voice
│   ├── check_mic.py         # lists microphones
│   ├── tests/               # automated tests (no hardware or API keys needed)
│   ├── BUILD.md             # optional: standalone installer notes
│   └── .env.example
├── frontend/
│   ├── main.js              # Electron main process (also launches/restarts the backend)
│   ├── index.html, renderer.js
│   ├── face.js              # the 3D robot face
│   └── vendor/three.min.js  # Three.js r149, bundled so it works offline
├── docs/                    # architecture, development notes, screenshots
├── setup.ps1, start.ps1, start-kiosk.bat
└── SETUP.md                 # installing on the kiosk PC
```

## Tests

The tests use simulated microphones and mocked network connections, so they need no hardware or API keys:

```powershell
cd backend
python tests\test_stt.py
python tests\test_gemini_client.py
python tests\test_routing.py
```

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| No sound | Check the Windows default **output** device, then restart. Sound plays in the Electron window, so both processes must be running. |
| Wakes up rarely | Run with `DEBUG_WAKE_WORD=1`, add what it actually hears to `WAKE_PHRASES`. A better microphone helps most. |
| "No speech heard" while talking | Raise the mic level in Windows or set `STT_SILENCE_THRESHOLD=0.006`. |
| Question is cut off or garbled | Ask **after** the chime, not before it. |
| Face is a plain glowing orb | That PC could not start WebGL. Update the graphics driver. Everything else still works. |
| Hausa does nothing | Run `python backend/gemini_check.py`; it shows which step fails (often a renamed model). |
| Crashes with a Unicode error under Electron | The backend forces UTF-8 output; if you changed `main.js`, keep `PYTHONIOENCODING=utf-8`. |

## Privacy and cost

- English and Turkish: only **text** is sent to Anthropic and ElevenLabs. Audio stays on the PC.
- Hausa: the visitor's **recorded voice** is sent to Google Gemini. Check Google's data terms for your plan and tell management before enabling it.
- Anthropic, ElevenLabs and Gemini are pay-per-use. Set spending limits on all three accounts; an unattended kiosk can be talked to all day.

## Known limitations

- Needs an internet connection for replies and voice. Failures are handled gracefully, but it can't answer offline.
- The wake word is a speech-recognition model checking short audio chunks, not a dedicated wake-word engine, so it reacts about 3 seconds after the phrase and the invented word "iNovaTIC" is hard for it. Greetings such as "hey" and "hello" also trigger it by design. A trained engine (for example Porcupine or openWakeWord) would be the proper upgrade.
- Accuracy depends heavily on the microphone and room noise.

## Roadmap ideas

- A dedicated wake-word engine
- Usage analytics (most-asked questions) to improve the knowledge base
- One-click installer ([backend/BUILD.md](backend/BUILD.md) has the notes)
- More languages as speech recognition improves

## Credits

Built with [Anthropic Claude](https://www.anthropic.com), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [ElevenLabs](https://elevenlabs.io), [Google Gemini](https://ai.google.dev), [Electron](https://www.electronjs.org) and [Three.js](https://threejs.org) (MIT, license in `frontend/vendor/three.LICENSE.txt`).

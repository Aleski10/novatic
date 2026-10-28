# Setting up NovaTIC on the centre PC

Do these in order. Total time is roughly 30 to 40 minutes, most of it waiting
for downloads.

## Before you leave your laptop
- Get the code onto the centre PC either with `git clone` from the GitHub repo or from
  the project zip. Neither contains the `venv` or `node_modules` folders, which is correct:
  those are rebuilt on the new PC and cannot be copied between machines.
- Copy your `backend\.env` (it holds your API keys) onto a USB stick separately.
  Do not email it or upload it anywhere.
- On your laptop run `python --version` and note it. Install the SAME version on
  the centre PC, because that combination is the one proven to work.

## On the centre PC

**1. Install the tools**
- Python (same version as your laptop). On the first installer screen tick
  **"Add python.exe to PATH"**.
- Node.js (the LTS version).
- Close and reopen PowerShell afterwards so it sees them.

**2. Copy the project to `C:\NovaTIC`**
Use `C:\NovaTIC`, not the Desktop. Desktop and Documents are often synced by
OneDrive, which can lock files while the app runs.
Then put your `.env` file inside `C:\NovaTIC\backend\`.

**3. Run the one-time setup**
```
cd C:\NovaTIC
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
This creates the Python environment and installs everything (about 10 minutes).
The npm "vulnerabilities" warning is normal for Electron and can be ignored.

**4. First launch**
```
powershell -ExecutionPolicy Bypass -File .\start.ps1
```
The first time, it downloads the speech models (a few hundred MB, needs
internet). Wait until the terminal says `NovaTIC is ready`. The HuggingFace
symlink warnings are harmless.

**5. Check the audio on THIS machine**
Audio setups differ between PCs, so do not assume it matches your laptop.
- Windows Settings > System > Sound: set the correct **Output** (the speakers, not
  a monitor without speakers) and **Input** (the microphone you want).
- Raise the microphone level (Input > Properties) to about 80 to 100.
- Say "Hey iNovaTIC". You should hear the ding, then ask a question.
- If it mishears you, run with `$env:DEBUG_WAKE_WORD="1"` to see what it hears
  and add mishearings to `WAKE_PHRASES` in `backend\wake_word.py`.

**6. Kiosk settings (so it runs by itself)**
- **Never sleep:** Settings > System > Power > set Screen and Sleep to *Never*
  when plugged in.
- **Start on boot:** press Win+R, type `shell:startup`, and put a shortcut to
  `start-kiosk.bat` in that folder.
- **Log in automatically:** Win+R > `netplwiz` > untick "Users must enter a user
  name and password". Otherwise a reboot stops at the login screen.
- **No popups over the face:** turn on Do Not Disturb / Focus assist, and set
  Windows Update "active hours" to cover your opening hours.
- Esc exits fullscreen and Alt+F4 closes the app. Those are for staff only.

**7. Reboot test**
Restart the PC and touch nothing. NovaTIC should come back on its own. Then test
from where a visitor would really stand.

## Strongly recommended hardware
An external USB microphone (a desk or conference mic) and proper speakers. Your
laptop's built-in mic was the weakest link during testing, and a better mic is the
single biggest accuracy improvement available. Keep the mic away from the speakers.

## Hausa (optional, uses Gemini)
English and Turkish work without this. For Hausa:
1. Get a key at aistudio.google.com/apikey and put it in `backend\.env` as
   `GEMINI_API_KEY=...`
2. From `backend\` run `python gemini_check.py`. It tests speaking, listening and
   conversation in Hausa, and saves `gemini_test.wav` so you can hear the voice.
   If a step fails it says which one (Google renames models often; the model names
   are in `.env`).
3. Restart NovaTIC. The terminal should say `Gemini enabled for: ha`.
4. A visitor says "Hey iNovaTIC" (or "Sannu iNovaTIC"), waits for the ding, then
   speaks Hausa. NovaTIC detects Hausa and answers in Hausa.

**Privacy:** for Hausa turns only, the visitor's recorded voice is uploaded to
Google. English and Turkish turns never upload audio. Check Google's data terms
for the plan your key is on, and let management know before launch.

## Before going public
- Fill in real hours, contact details and prices in `backend\knowledge_base.md`.
- Set spending limits in the Anthropic Console and in ElevenLabs, since the kiosk
  makes paid calls whenever someone talks to it.
- Let a few staff try to break it first.

## If something goes wrong
- No sound: check the Windows default Output device, then restart the app.
- "No speech heard": raise the mic level, or set `STT_SILENCE_THRESHOLD=0.006` in `.env`.
- Face shows as a plain glowing orb: that PC could not start WebGL (3D). Update the
  graphics driver. Everything else still works.
- The backend restarts itself if it crashes. If it keeps crashing, read the terminal
  message (a wrong API key is the usual cause).

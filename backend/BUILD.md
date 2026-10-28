# Building a standalone installer (Option A)

This turns NovaTIC into a real one-click Windows app — no Python or Node
needed on the machine you install it on. This is worth doing once the app
is stable and you're ready to deploy it to the actual kiosk machine(s).

**Heads up before you start:** `faster-whisper` (used for wake-word
detection and transcription) depends on `ctranslate2`, which has large
native binaries. PyInstaller bundling of packages like this is known to be
occasionally finicky — it can build successfully but then fail at runtime
on the target machine if a native library didn't get picked up. Budget
some time to actually test the built exe on a second machine before
relying on it, and don't be surprised if it takes a couple of tries to get
right.

Do all of this on a Windows machine with your existing working venv (the
one where `python main.py` already runs correctly) — building on the same
setup that's already proven to work reduces the chance of packaging
issues.

## Step 1 — Build the backend into a standalone exe

```
cd backend
pip install pyinstaller
pyinstaller --name novatic-backend --onedir ^
    --collect-all sounddevice ^
    --collect-all faster_whisper ^
    --collect-all ctranslate2 ^
    --collect-all huggingface_hub ^
    main.py
```

Use `--onedir` (not `--onefile`) — onefile builds extract themselves to a
temp folder on every launch, which adds a noticeable startup delay and
also makes `sys.executable`-relative paths behave differently. `--onedir`
just runs directly.

This produces `backend/dist/novatic-backend/` containing
`novatic-backend.exe` plus its dependencies. Run the exe directly first
(double-click it, or run it from a terminal) and confirm a full
conversation works — wake word, transcription, Claude reply, audio —
before moving to Step 2. If wake-word detection or transcription silently
does nothing while the exe runs fine otherwise, that's the
faster-whisper/ctranslate2 bundling issue mentioned above — check the
`_internal` folder next to the exe for missing `.dll` files as a starting
point.

Note: `knowledge_base.md` and `.env` are deliberately NOT bundled inside
the exe — keep them as separate files sitting next to it, exactly as they
are now. That's what makes editing the knowledge base later just "open
the file, edit, save" instead of "rebuild the whole app."

## Step 2 — Build the Electron installer

The `frontend/package.json` in this project is already configured to
package the backend's `dist/novatic-backend` folder plus `knowledge_base.md`
and `.env` into the installer's resources automatically. From `frontend/`:

```
npm install
npm run dist
```

This produces a Windows installer (`.exe`) under `frontend/dist/`. That's
the single file you'd hand to someone, or use to install NovaTIC on the
actual kiosk machine — no Python, no Node, no manual setup steps.

## About the .env file

The installer will bundle whatever's in `backend/.env` at build time —
meaning your API keys travel with the installer. Be deliberate about who
you give it to:
- For the real kiosk machine(s) you personally control — this is fine,
  it's exactly what you want (zero-setup install).
- For handing to someone else "just to try it" — think about whether you
  want your API usage/cost tied to a build that leaves your hands. If not,
  build a version with `.env` left blank and have them fill it in
  themselves after installing (or better, just let them test on your own
  machine per the earlier conversation, which stays free of this
  concern entirely).

const { app, BrowserWindow } = require("electron");
const path = require("path");
const { spawn } = require("child_process");

let backendProcess = null;
let mainWindow = null;
let quitting = false;
let startedAt = 0;
let quickCrashes = 0;

// Starts the Python backend as a child process, so a staff member (or you)
// only has to launch this one Electron app — no separate terminal window
// running `python main.py` by hand anymore.
//
// - In development (npm start from source), this runs `python main.py`
//   from ../backend, same as before, just automated.
// - In a future packaged build (see backend/BUILD.md for turning main.py
//   into a standalone novatic-backend.exe with PyInstaller), this instead
//   runs that bundled exe from the app's resources folder. That path is
//   already wired up below so no code changes are needed once that exe
//   exists — just build it and point electron-builder's extraResources at
//   it (see frontend/package.json's "build" section).
function startBackend() {
  const isDev = !app.isPackaged;

  // PYTHONIOENCODING forces the spawned Python process to use UTF-8 for
  // stdout/stderr regardless of what console codepage it inherits — without
  // this, Windows can default to cp1252, which crashes the very first
  // print() containing an emoji.
  const backendEnv = { ...process.env, PYTHONIOENCODING: "utf-8" };

  if (isDev) {
    const backendDir = path.join(__dirname, "..", "backend");
    backendProcess = spawn("python", ["main.py"], {
      cwd: backendDir,
      stdio: "inherit",
      windowsHide: false,
      env: backendEnv,
    });
  } else {
    const backendDir = path.join(process.resourcesPath, "backend");
    const backendExe = path.join(backendDir, "novatic-backend.exe");
    backendProcess = spawn(backendExe, {
      cwd: backendDir,
      stdio: "inherit",
      env: backendEnv,
    });
  }

  startedAt = Date.now();

  backendProcess.on("error", (err) => {
    console.error("Failed to start the NovaTIC backend:", err);
  });
  backendProcess.on("exit", (code) => {
    console.log(`NovaTIC backend exited with code ${code}`);
    backendProcess = null;
    if (quitting) return;

    // Unattended kiosk: if the backend dies (network blip, crash), bring it
    // back automatically. Back off if it keeps dying right away (e.g. a
    // missing API key) so it doesn't spin the CPU in a tight loop.
    quickCrashes = Date.now() - startedAt < 60000 ? quickCrashes + 1 : 0;
    const delay = Math.min(30000, 3000 * (quickCrashes + 1));
    console.log(`Restarting the NovaTIC backend in ${delay / 1000}s...`);
    setTimeout(() => { if (!quitting) startBackend(); }, delay);
  });
}

function stopBackend() {
  quitting = true;
  if (backendProcess && !backendProcess.killed) {
    backendProcess.kill();
    backendProcess = null;
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    fullscreen: true,       // kiosk display for the centre PC
    autoHideMenuBar: true,
    backgroundColor: "#05070d",
    webPreferences: {
      contextIsolation: true,
    },
  });

  mainWindow.loadFile("index.html");

  // Press Esc to exit fullscreen/kiosk mode during setup and testing.
  mainWindow.webContents.on("before-input-event", (event, input) => {
    if (input.key === "Escape") {
      mainWindow.setFullScreen(false);
    }
  });
}

app.whenReady().then(() => {
  startBackend();
  // renderer.js already retries the websocket connection every 1.5s on
  // its own, so there's no race condition here even though the backend
  // takes a moment to finish loading its models before it's ready.
  createWindow();
});

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", stopBackend);

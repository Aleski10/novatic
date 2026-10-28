# Launches NovaTIC. Electron will automatically start the Python backend
# itself (see frontend\main.js) - you only need to run this one script.
# Place this file directly in the same folder as backend\ and frontend\.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

# Activate the backend's venv so Electron's spawned "python" resolves to
# the right interpreter with all dependencies installed.
& "$root\backend\venv\Scripts\Activate.ps1"

Set-Location "$root\frontend"
npm start

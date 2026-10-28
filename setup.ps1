# One-time setup for NovaTIC. Run this once after copying the project to a
# new machine. Place this file directly in the same folder as backend\ and
# frontend\ (e.g. C:\Users\Aleski\desktop\novatic\setup.ps1). After this,
# just run start.ps1 to launch NovaTIC - no more manually running python
# and Electron in two separate terminals.
#
# Requires Python 3.10+ and Node.js already installed on the machine.

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "== Setting up NovaTIC backend ==" -ForegroundColor Cyan
Set-Location "$root\backend"
if (-not (Test-Path "venv")) {
    python -m venv venv
}
.\venv\Scripts\pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ""
    Write-Host "Created backend\.env from the template - open it and fill in" -ForegroundColor Yellow
    Write-Host "your ANTHROPIC_API_KEY and ELEVENLABS_API_KEY before running." -ForegroundColor Yellow
    Write-Host ""
}

Write-Host "== Setting up NovaTIC frontend ==" -ForegroundColor Cyan
Set-Location "$root\frontend"
npm install

Write-Host ""
Write-Host "Setup complete. Edit backend\.env with your API keys, then run start.ps1." -ForegroundColor Green

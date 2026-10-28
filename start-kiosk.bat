@echo off
rem Launches NovaTIC. Put a SHORTCUT to this file in the Windows Startup
rem folder (press Win+R, type shell:startup) so NovaTIC starts on every boot.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"

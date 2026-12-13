@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Create-App-Shortcut.ps1"
if errorlevel 1 pause

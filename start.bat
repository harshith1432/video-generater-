@echo off
cd /d "%~dp0"
rem The brackets make Windows read everything first, so an update can replace this file safely.
(
  powershell -NoProfile -ExecutionPolicy Bypass -File update.ps1
  uv run --no-dev videogen app || pause
  exit /b
)

@echo off
cd /d "%~dp0"
uv run --no-dev videogen app
if errorlevel 1 pause

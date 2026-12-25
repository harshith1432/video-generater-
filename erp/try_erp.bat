@echo off
rem Opens the try-out version with made-up people. Nothing here is real, and it can only be reached from this PC.
cd /d "%~dp0"
set ERP_DEMO=1
where uv >nul 2>nul || (echo The program "uv" is missing. Run setup.bat of the video app first. & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo FFmpeg is missing. Run setup.bat of the video app first. & pause & exit /b 1)
uv run --no-dev python manage.py serve --worker stand-in || pause

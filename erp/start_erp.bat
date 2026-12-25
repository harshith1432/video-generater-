@echo off
rem Opens the real ERP on this PC. The first time, it asks for the name and password of the administrator.
cd /d "%~dp0"
where uv >nul 2>nul || (echo The program "uv" is missing. Run setup.bat of the video app first. & pause & exit /b 1)
uv run --no-dev python manage.py first_admin --if-missing || (pause & exit /b 1)
uv run --no-dev python manage.py serve || pause

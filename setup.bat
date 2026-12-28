@echo off
rem Double-click this file to set up the bot on Windows.
cd /d "%~dp0"
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && goto found
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && goto found
echo Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" in the installer, then double-click this file again.
pause
exit /b 1
:found
%PY% moodle_bot.py setup
pause

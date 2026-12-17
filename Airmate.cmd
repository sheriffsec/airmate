@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\pythonw.exe" goto setup
if not exist "dist\desktop-session.exe" goto setup
if /i "%~1"=="--storage" goto storage
if /i "%~1"=="--demo" goto demo
start "" ".venv\Scripts\pythonw.exe" "desktop\windows_ui.py"
exit /b %errorlevel%
:storage
".venv\Scripts\python.exe" desktop\storage.py
exit /b %errorlevel%
:demo
".venv\Scripts\python.exe" desktop\demo.py
exit /b %errorlevel%
:setup
echo Run Setup.cmd first.
if not defined CI pause
exit /b 1

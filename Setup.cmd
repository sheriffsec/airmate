@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not "%~1"=="" if /i not "%~1"=="--voice" goto usage
if exist "%PY%" goto install
py -3.13 -m venv .venv
if errorlevel 1 py -3.12 -m venv .venv
if not exist "%PY%" goto needpython
:install
"%PY%" -c "import tkinter,sys; assert (3,12) <= sys.version_info[:2] <= (3,13) and sys.maxsize > 2**32" || goto needpython
set "EXTRA=."
if /i "%~1"=="--voice" set "EXTRA=.[voice,local-stt]"
"%PY%" -m pip install --disable-pip-version-check --no-cache-dir -e "%EXTRA%" || goto fail
if /i not "%~1"=="--voice" goto build
if not defined FREEFALL_MODELS_DIR set "FREEFALL_MODELS_DIR=%CD%\.models"
"%PY%" -m freefall speech-model install whisper:small || goto fail
:build
if not exist clients\Cargo.toml goto check
"%PY%" desktop\build.py || goto fail
:check
if not exist dist\desktop-session.exe goto fail
"%PY%" desktop\demo.py || goto fail
"%PY%" desktop\storage.py
"%PY%" desktop\menu.py
if errorlevel 1 echo Start menu shortcut unavailable. You can still use Airmate.cmd.
echo Open Airmate.cmd to choose an account and startup options.
if not defined CI start "" ".venv\Scripts\pythonw.exe" "desktop\windows_ui.py"
exit /b 0
:usage
echo Usage: Setup.cmd [--voice]
exit /b 2
:needpython
echo Install 64-bit Python 3.13 or 3.12 with the py launcher and Tcl/Tk.
:fail
echo Setup could not finish. Check the error above and README.md.
if not defined CI pause
exit /b 1

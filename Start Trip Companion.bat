@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import flask, waitress" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
echo.
echo Open http://127.0.0.1:5000 in your browser.
echo Keep this window open while using Trip Companion.
echo Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" -m waitress --listen=127.0.0.1:5000 --call app:create_app
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Trip Companion could not start. Check the message above and README.md.
pause
exit /b 1

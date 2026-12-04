@echo off
title TendekAI
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto installed
echo Creating a private Python environment. First time only, please wait...
python -m venv .venv
if errorlevel 1 goto nopython
:installed
call ".venv\Scripts\activate.bat"
echo Installing packages. This can take a minute the first time...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto pipfail
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo   TendekAI is starting...
echo   App:         http://localhost:8000
echo   Judge view:  http://localhost:8000/judge
echo   To stop it, press Ctrl+C in this window.
echo.
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
goto end
:nopython
echo.
echo   Python was not found. Install it from python.org and TICK "Add python.exe to PATH".
pause
goto end
:pipfail
echo.
echo   Installing packages failed. Check your internet connection and try again.
pause
:end

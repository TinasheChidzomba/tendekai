@echo off
title TendekAI - CAIMEX check
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto norun
call ".venv\Scripts\activate.bat"
if not exist ".env" copy ".env.example" ".env" >nul
python scripts\check_caimex.py
pause
goto end
:norun
echo Run run.bat once first, then try again.
pause
:end

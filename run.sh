#!/usr/bin/env bash
# Mac/Linux version of run.bat
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install --quiet -r requirements.txt
[ -f .env ] || cp .env.example .env
echo "TendekAI: http://localhost:8000   Judge view: http://localhost:8000/judge"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

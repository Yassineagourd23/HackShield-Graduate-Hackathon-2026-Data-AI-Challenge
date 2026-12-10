@echo off
title VeriClaim Shield Launcher (Squad IGOV)
echo Starting VeriClaim Shield Backend (:8000) and Frontend (:3000)...

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

start "VeriClaim Backend (FastAPI :8000)" cmd /k "cd /d "%ROOT%\backend" && set PYTHONPATH=. && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "VeriClaim Frontend (Next.js :3000)" cmd /k "cd /d "%ROOT%\frontend" && npm run dev"

echo.
echo Backend API:  http://127.0.0.1:8000/docs
echo Frontend App: http://localhost:3000
echo Wait ~5 seconds for servers to start, then open http://localhost:3000
timeout /t 5 /nobreak >nul
start http://localhost:3000

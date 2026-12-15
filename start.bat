@echo off
title EVO-LOG - API :7100 / Web :7200
set "PY=%~dp0evo-log-backend\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
start "EVO-LOG API (:7100)" cmd /k "cd /d %~dp0evo-log-backend && %PY% -m uvicorn app.main:app --host 127.0.0.1 --port 7100"
start "EVO-LOG Web (:7200)" cmd /k "cd /d %~dp0evo-log-frontend && set NEXT_PUBLIC_API_URL=http://localhost:7100&& npm run dev -- -p 7200"
echo API  : http://localhost:7100/docs
echo Web  : http://localhost:7200

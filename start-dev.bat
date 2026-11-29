@echo off
REM Lanceur dev EVO-LOG : demande les donnees de test puis demarre backend+frontend
cd /d "%~dp0evo-log-backend"
.venv\Scripts\python.exe scripts\dev_start.py %*

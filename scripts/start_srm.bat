@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Python virtualenv not found at backend\.venv
  exit /b 1
)
echo Starting NovaChain SRM on http://127.0.0.1:8010/ ...
".venv\Scripts\python.exe" -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8010

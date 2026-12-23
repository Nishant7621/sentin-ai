@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "DEMO_MODE=true"
set "LLM_PROVIDER=ollama"
set "OLLAMA_MODEL=mistral:latest"
set "OLLAMA_URL=http://127.0.0.1:11434"
set "DATABASE_URL=sqlite:///./sentin-demo.db"
set "READONLY_DATABASE_URL=sqlite:///./sentin-demo.db"
set "REPORTS_DIR=%CD%\data\reports"
set "EXTERNAL_EMBEDDINGS=false"
set "ATLAS_API_KEY="
set "TENANT_KEYS={}"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto failed
)
set "py=.venv\Scripts\python.exe"
"%py%" -c "import fastapi,uvicorn,requests,pydantic_settings,sqlalchemy,reportlab" >nul 2>&1
if errorlevel 1 (
  "%py%" -m pip install -r backend\requirements.txt || goto failed
)
curl.exe --silent --fail --max-time 3 http://127.0.0.1:11434/api/tags >nul
if errorlevel 1 if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
"%py%" backend\start_demo.py
if errorlevel 1 goto failed
exit /b
:failed
echo Launch failed. Check the error above or whether port 8791 is already in use.
pause
exit /b 1

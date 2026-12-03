@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Project .venv is missing. Create it and install requirements first.
    exit /b 1
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m backend.app.knowledge_base.serve_knowledge_base %*
exit /b %errorlevel%

@echo off
setlocal

:: 100% D:\AI isolation - zero C: drive temp or cache
set TEMP=D:\AI\temp
set TMP=D:\AI\temp
set PIP_CACHE_DIR=D:\AI\cache\pip
set HF_HOME=D:\AI\cache\huggingface
set TORCH_HOME=D:\AI\cache\torch
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set ANONYMIZED_TELEMETRY=False
set OLLAMA_MODELS=D:\AI\models
set OLLAMA_HOST=127.0.0.1:11434
set OLLAMA_KEEP_ALIVE=5m

:: Start portable Ollama locally ONLY for this session
tasklist /FI "IMAGENAME eq ollama.exe" 2>NUL | find /I /N "ollama.exe">NUL
if "%ERRORLEVEL%"=="1" (
    start "" /B "D:\AI\ollama\ollama.exe" serve
    timeout /t 3 /nobreak >nul
)

:: Launch sandboxed Jarvis coordinator
"D:\AI\jarvis\venv\Scripts\python.exe" "D:\AI\jarvis\main.py"

:: Auto-stop Ollama when Jarvis exits so nothing stays in background
taskkill /F /IM ollama.exe >nul 2>&1
endlocal

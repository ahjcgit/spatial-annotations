@echo off
rem GPU experiment server: port 11436, integrated Arc GPU enabled, 8192-token context, model kept loaded.
set OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe
curl -s http://127.0.0.1:11436/api/version >nul 2>&1 && exit /b 0
rem Free shared memory: unload models held by the CPU experiment server and the default server.
for %%M in (minicpm-v:8b ministral-3:8b qwen3-vl:8b-instruct qwen3-vl:8b) do (
  curl -s http://127.0.0.1:11435/api/generate -d "{\"model\":\"%%M\",\"keep_alive\":0}" >nul 2>&1
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"%%M\",\"keep_alive\":0}" >nul 2>&1
)
set OLLAMA_HOST=127.0.0.1:11436
set OLLAMA_CONTEXT_LENGTH=8192
set OLLAMA_KEEP_ALIVE=-1
set OLLAMA_IGPU_ENABLE=1
start "Ollama GPU experiment server (port 11436) - keep open" /min cmd /c ""%OLLAMA%" serve > "%~dp0logs\gpu-server.log" 2>&1"
timeout /t 10 /nobreak >nul
curl -s http://127.0.0.1:11436/api/version >nul 2>&1 || (echo Could not start Ollama on port 11436 & exit /b 1)
exit /b 0

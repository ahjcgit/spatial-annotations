@echo off
rem usage: n5_run.bat MODEL TAG PLAN OUTDIR FORMAT TEMPERATURE SEED
rem Runs one round with the n=5 runner (kit-n5). Resumes if the folder already has run.json.
setlocal
cd /d "%~dp0"
set RESUME=
if exist %4\run.json set RESUME=--resume
echo [%date% %time%] %2 %4 format=%5 temperature=%6 seed=%7 %RESUME%
.venv\Scripts\python.exe kit-n5\drive_vlm_matrix.py matrix-run --plan %3 --out %4 --model %1 --endpoint http://127.0.0.1:11436/v1 --timeout 900 --setup setup-%2-n5.json --box-format %5 --temperature %6 --sample-seed %7 %RESUME% > %4.log 2>&1
echo EXIT %ERRORLEVEL% >> %4.log
echo [%date% %time%] finished %4 exit %ERRORLEVEL%
endlocal

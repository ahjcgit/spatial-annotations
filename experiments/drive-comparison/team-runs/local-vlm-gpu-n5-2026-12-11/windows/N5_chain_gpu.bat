@echo off
rem n=5 chain on the Arc GPU (port 11436): 5 sampled rounds per model, temperature 0.7, seeds 1-5, full 75-request plan.
rem Box formats from the pilot: Qwen original bbox_1000, Ministral 0-1 fractions (unit), MiniCPM-V box_2d.
rem Safe to re-run: finished rounds are skipped, interrupted rounds resume.
cd /d "%~dp0"
title n=5 GPU runs - keep open, keep the PC awake and plugged in
call start_server_gpu.bat || (echo Could not start the GPU server & pause & exit /b 1)
echo START %date% %time% > n5\chain-progress.txt
call n5_setup.bat qwen3-vl:8b-instruct qwen3vl-8b
for %%S in (1 2 3 4 5) do call :round qwen3-vl:8b-instruct qwen3vl-8b orig %%S
call n5_setup.bat ministral-3:8b ministral3-8b
for %%S in (1 2 3 4 5) do call :round ministral-3:8b ministral3-8b unit %%S
call n5_setup.bat minicpm-v:8b minicpmv-8b
for %%S in (1 2 3 4 5) do call :round minicpm-v:8b minicpmv-8b box2d %%S
echo ALL_DONE %date% %time% >> n5\chain-progress.txt
echo All 15 rounds finished. This window closes in 60 seconds.
timeout /t 60 >nul
exit /b 0

:round
findstr /c:"EXIT 0" n5\%2-r%4.log >nul 2>&1 && (echo skip %2 r%4 already done & exit /b 0)
call n5_run.bat %1 %2 kit\plan n5\%2-r%4 %3 0.7 %4
echo %2 r%4 %date% %time% >> n5\chain-progress.txt
exit /b 0

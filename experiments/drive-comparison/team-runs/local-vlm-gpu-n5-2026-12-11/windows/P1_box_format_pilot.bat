@echo off
rem Box-format pilot: Ministral 3 8B and MiniCPM-V 8B, 5 scenes x 2 conditions, temperature 0, three alternative box formats.
cd /d "%~dp0"
title Box-format pilot - keep open
call start_server_gpu.bat || (echo Could not start the GPU server & pause & exit /b 1)
call n5_setup.bat ministral-3:8b ministral3-8b
for %%F in (box2d pixel unit) do call n5_run.bat ministral-3:8b ministral3-8b kit-n5\pilot-plan n5\pilot\ministral3-8b-%%F %%F 0 42
call n5_setup.bat minicpm-v:8b minicpmv-8b
for %%F in (box2d pixel unit) do call n5_run.bat minicpm-v:8b minicpmv-8b kit-n5\pilot-plan n5\pilot\minicpmv-8b-%%F %%F 0 42
echo PILOT_DONE %date% %time% > n5\pilot\DONE.txt
echo Pilot finished. This window closes in 60 seconds.
timeout /t 60 >nul

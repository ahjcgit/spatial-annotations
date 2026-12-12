@echo off
rem usage: n5_setup.bat MODEL TAG  - unloads other models, warms this one up, records setup-TAG-n5.json
cd /d "%~dp0"
.venv\Scripts\python.exe make_setup.py %1 http://127.0.0.1:11436 setup-%2-n5.json > logs\%2-n5-setup.log 2>&1
type logs\%2-n5-setup.log

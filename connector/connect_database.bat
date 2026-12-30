@echo off
cd /d "%~dp0"
if exist ..\venv\Scripts\python.exe (..\venv\Scripts\python.exe connect_database.py %*) else (py -3 connect_database.py %*)
pause

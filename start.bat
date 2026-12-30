@echo off
rem Double-click me. Prepares everything that is missing, then opens Saedni in the browser.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python start.py) else (py -3 start.py)
echo.
pause

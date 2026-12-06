@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -u run_live.py --open
) else (
    py -3 -u run_live.py --open
)
pause

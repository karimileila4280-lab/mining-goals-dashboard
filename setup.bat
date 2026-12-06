@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py
%PY% -m pip install -r requirements.txt
echo.
echo --- تست آهن‌آنلاین ---
%PY% steel_fetch.py
echo.
echo نصب تمام شد. حالا run_brief.bat را بزنید.
pause

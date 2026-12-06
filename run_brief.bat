@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
where py >nul 2>nul && set PY=py
echo در حال ساخت برگه؛ ممکن است ۱ تا ۳ دقیقه طول بکشد...
%PY% -u generate_brief.py %*
if errorlevel 1 echo *** خطا؛ پیام بالا را ببینید ***
echo.
echo خروجی: output\Morning_Brief.html
pause

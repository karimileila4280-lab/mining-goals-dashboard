@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
where py >nul 2>nul && set PY=py
echo بات تلگرام روشن است؛ این پنجره را نبندید. (VPN باید روشن باشد)
%PY% -u telegram_bot.py
pause

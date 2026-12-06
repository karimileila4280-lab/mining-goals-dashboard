@echo off
chcp 65001 >nul
REM بات با هر بار ورود به ویندوز خودکار روشن شود
schtasks /Create /F /SC ONLOGON /TN "Brief Telegram Bot" /TR "\"%~dp0run_bot.bat\""
echo برای حذف:  schtasks /Delete /TN "Brief Telegram Bot" /F
pause

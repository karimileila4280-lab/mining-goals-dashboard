@echo off
chcp 65001 >nul
REM اجرای خودکار هر روز ۷:۳۰ (کامپیوتر باید روشن باشد)
schtasks /Create /F /SC DAILY /ST 07:30 /TN "Morning Brief" /TR "\"%~dp0run_brief.bat\""
echo برای حذف:  schtasks /Delete /TN "Morning Brief" /F
pause

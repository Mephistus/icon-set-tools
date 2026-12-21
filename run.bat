@echo off
setlocal
title Icon Reroller

python "%~dp0set_icons.py" %*
set "icon_exit_code=%errorlevel%"
if not "%icon_exit_code%"=="0" echo Icon Reroller exited with code %icon_exit_code%.

echo.
pause
exit /b %icon_exit_code%

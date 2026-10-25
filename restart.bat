@echo off
chcp 65001 >nul
title Resource Share Site - restart
cd /d "%~dp0"

echo.
echo   ============================================
echo      Restarting site (port 3000)
echo   ============================================
echo.

rem ---- 1) kill whatever is listening on 3000 ----
set "FOUND="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":3000" ^| findstr "LISTENING"') do (
  set "FOUND=1"
  taskkill /F /PID %%p >nul 2>nul
)

if defined FOUND (
  echo   [OK] old process stopped, waiting 1s ...
  ping -n 2 127.0.0.1 >nul
) else (
  echo   [INFO] nothing was listening on 3000, starting fresh ...
)
echo.

rem ---- 2) start again (start.bat also opens the browser) ----
call "%~dp0start.bat"

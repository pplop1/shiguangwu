@echo off
chcp 65001 >nul
title Resource Share Site
cd /d "%~dp0"

echo.
echo   ============================================
echo      Resource Share Site  -  starting...
echo   ============================================
echo.

rem ---- find node: use system node first, fall back to bundled one ----
where node >nul 2>nul
if %errorlevel%==0 (
  set "NODE=node"
) else (
  set "NODE=C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
)

"%NODE%" -v >nul 2>nul
if %errorlevel% NEQ 0 (
  echo   [ERROR] Node.js not found.
  echo   Please install Node.js from https://nodejs.org first.
  echo.
  pause
  exit /b 1
)

rem ---- open the browser after 2 seconds ----
start "" /b cmd /c "ping -n 3 127.0.0.1 >nul ^& start http://localhost:3000"

rem ---- read admin path from config.js so this line is never stale ----
set "ADMINPATH="
for /f "delims=" %%i in ('"%NODE%" -e "console.log(require('./server/config.js').adminPath)" 2^>nul') do set "ADMINPATH=%%i"

echo   Website : http://localhost:3000
echo   Admin   : http://localhost:3000%ADMINPATH%
echo.
echo   (change the admin path in server\config.js, then restart)
echo   Do NOT close this window while using the site.
echo.

"%NODE%" server\server.js

echo.
echo   Server stopped. Press any key to close.
pause >nul

@echo off
rem ApplyCrew: lets the crew use your own Chrome or Edge (Windows). Double-click to start; keep this window open.
title ApplyCrew - Use my Chrome
set "TOKEN_FILE=%USERPROFILE%\.applycrew\chrome-token"
where npx >nul 2>nul
if errorlevel 1 (
  echo Node.js is needed ^(free^). Install it from https://nodejs.org, then open this again.
  start "" "https://nodejs.org/en/download"
  pause
  exit /b 1
)
for %%A in ("%TOKEN_FILE%") do if %%~zA==0 del "%TOKEN_FILE%"
if not exist "%TOKEN_FILE%" (
  echo First time only: in Chrome, click the Playwright extension's icon and copy the token it shows.
  powershell -NoProfile -Command "$t = Read-Host 'Paste the token here and press Enter'; $t = ($t -replace '.*=','').Trim(); New-Item -ItemType Directory -Force (Split-Path $env:TOKEN_FILE) | Out-Null; Set-Content -NoNewline -Path $env:TOKEN_FILE -Value $t"
)
set /p PLAYWRIGHT_MCP_EXTENSION_TOKEN=<"%TOKEN_FILE%"
echo.
echo The helper is starting. Keep this window and Chrome open while the crew works.
echo To stop, close this window.
echo.
call npx -y @playwright/mcp@0.0.86 --extension --port 8931 --blocked-origins "http://localhost:*;http://127.0.0.1:*" --allowed-hosts "host.docker.internal:8931,localhost:8931,127.0.0.1:8931"
pause

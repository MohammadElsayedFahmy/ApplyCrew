@echo off
rem Gets the newest version and restarts the app (Windows, for a copy cloned with git). Double-click it in the app's folder.
rem Your CV, sign-ins and history stay: they live in Docker, not in this folder.
title Update
cd /d "%~dp0"
echo Updating the app in %CD%
echo.
docker info >nul 2>nul || (echo Open Docker Desktop first and wait until it says Engine running, then open this again. & pause & exit /b 1)
echo 1. Getting the new version...
git -c safe.directory=* pull --ff-only || (echo. & echo Getting the new version failed, so nothing was changed. Take a photo of this window and send it. & pause & exit /b 1)
echo 2. Restarting the app ^(after an update this takes a few minutes^)...
docker compose up -d --build || (echo. & echo The new version didn't start. Take a photo of this window and send it. & pause & exit /b 1)
echo.
echo Done. Open http://localhost:8080 - the version number is at the bottom of the page.
pause

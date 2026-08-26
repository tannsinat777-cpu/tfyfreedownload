@echo off
title TFY FreeDownloader - Update All Dependencies
color 0e
chcp 65001 >nul

echo ================================================================
echo      🔄 TFY FreeDownloader - Update System
echo ================================================================
echo.

cd /d "%~dp0"

echo [1/3] Updating pip installer...
python -m pip install --upgrade pip --quiet

echo [2/3] Updating yt-dlp to latest version...
python -m pip install --upgrade yt-dlp --no-warn-script-location

echo [3/3] Updating all dependencies in requirements.txt...
python -m pip install --upgrade -r requirements.txt --no-warn-script-location

echo.
echo [Optional] Checking Cloudflare Tunnel update...
if exist ".\bin\cloudflared.exe" (
    .\bin\cloudflared.exe update
)

echo.
echo ================================================================
echo      ✅ Update Completed Successfully!
echo ================================================================
echo.
pause

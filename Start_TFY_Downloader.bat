@echo off
title TFY FreeDownloader - 1-Click Video Downloader
color 0b
chcp 65001 >nul

cd /d "%~dp0"

echo ================================================================
echo      🚀 TFY FreeDownloader (All-in-One Video Downloader)
echo      🔥 Supports YouTube, Facebook, TikTok, Instagram & more!
echo ================================================================
echo.

echo [1/2] Checking dependencies...
python -m pip install -r requirements.txt --quiet --no-warn-script-location

echo [2/2] Launching TFY FreeDownloader Server...
echo.

python launcher_local.py
pause

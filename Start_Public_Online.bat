@echo off
title TFY FreeDownloader - PUBLIC ONLINE WEB SERVER
color 0a
chcp 65001 >nul

cd /d "%~dp0"

echo ================================================================
echo      🌐 TFY FreeDownloader (PUBLIC ONLINE WEB ACCESS)
echo      🚀 Starting Local Server + Cloudflare Global Secure Tunnel...
echo ================================================================
echo.

echo [1/2] Checking dependencies...
python -m pip install -r requirements.txt --quiet --no-warn-script-location

echo [2/2] Launching server & Cloudflare Tunnel...
echo.

python launcher_public.py
pause

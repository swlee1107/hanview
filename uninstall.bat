@echo off
chcp 65001 >nul
title hanview 바로가기 제거

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"

echo.
pause

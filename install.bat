@echo off
chcp 65001 >nul
title hanview 설치

echo ================================================
echo   hanview (한글 텍스트 뷰어) Windows 설치
echo ================================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"

echo.
pause

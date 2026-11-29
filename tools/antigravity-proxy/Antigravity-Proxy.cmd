@echo off
setlocal
chcp 65001 >nul
set "PS1=%~dp0Antigravity-Proxy.ps1"

if not exist "%PS1%" (
    echo [ERROR] Antigravity-Proxy.ps1 not found next to this file.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
if errorlevel 1 (
    echo.
    echo Launch failed. See log: %LOCALAPPDATA%\AntigravityProxy\launcher.log
    pause
    exit /b 1
)
exit /b 0
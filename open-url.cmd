@echo off
rem ============================================================
rem  Open a URL with the default browser.
rem  Usage:
rem     open-url.cmd "https://github.com/wjh-ux/lerobot-win-toolkit"
rem  ASCII only: CMD renders Chinese in the OEM code page.
rem ============================================================
setlocal
if "%~1"=="" (
    echo Usage: open-url.cmd "https://..."
    exit /b 1
)

rem Try the shell's URL handler first (works even when a browser is minimized)
start "" "%~1"
if errorlevel 1 (
    rem Fallback: hand it to PowerShell's Start-Process
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process '%~1'"
)
exit /b 0

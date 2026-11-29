@echo off
rem ============================================================
rem  LeRobot Toolkit - Windows GUI launcher
rem  Double-click to open the windowed toolkit.
rem  ASCII only on purpose: CMD renders Chinese in OEM code page.
rem ============================================================
setlocal
cd /d "%~dp0"

if not exist "%~dp0app\main.py" (
    echo [ERROR] app\main.py not found. Keep this file next to the app folder.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\run-gui.ps1" %*
if errorlevel 1 pause

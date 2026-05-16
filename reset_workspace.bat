@echo off
setlocal

cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\reset_workspace.ps1"

if errorlevel 1 (
    echo.
    echo [mcm] Reset failed.
    pause
    exit /b 1
)

echo.
echo [mcm] Workspace reset finished.
pause
endlocal

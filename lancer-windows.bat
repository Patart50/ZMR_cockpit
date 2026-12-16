@echo off
chcp 65001 >nul
title zmr-cockpit
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 zmr_cockpit.py %*
) else (
    python zmr_cockpit.py %*
)
if errorlevel 1 (
    echo.
    echo Python 3.10 ou plus recent est necessaire : https://www.python.org/downloads/
    echo Cochez "Add python.exe to PATH" pendant l installation.
)
pause

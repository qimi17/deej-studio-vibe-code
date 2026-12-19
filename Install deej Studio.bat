@echo off
title Install deej Studio
cd /d "%~dp0"
echo.
echo   ==============================================
echo     deej Studio - one-time setup
echo   ==============================================
echo.

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY ( where python >nul 2>&1 && set "PY=python" )
if not defined PY goto :nopython

%PY% --version >nul 2>&1
if errorlevel 1 goto :nopython

%PY% install.py
if errorlevel 1 (
    echo.
    pause
    exit /b 1
)
timeout /t 4 >nul
exit /b 0

:nopython
echo   Python isn't installed yet.
echo.
echo   1. Go to https://www.python.org/downloads/
echo   2. Install Python 3.10 or newer
echo   3. On the first screen, tick  [x] Add Python to PATH
echo   4. Double-click this file again
echo.
pause
exit /b 1

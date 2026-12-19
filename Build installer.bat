@echo off
title Build deej Studio installer
cd /d "%~dp0"
echo.
echo   ==============================================
echo     Building  "deej Studio Setup.exe"
echo   ==============================================
echo.

:: ---- 1. Python -------------------------------------------------------------
set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY ( where python >nul 2>&1 && set "PY=python" )
if not defined PY (
    echo   Python isn't installed. Get it from https://www.python.org/downloads/
    echo   and tick "Add Python to PATH". Then run this file again.
    pause & exit /b 1
)

:: ---- 2. Packages + PyInstaller ---------------------------------------------
echo   [1/3] Installing the parts it needs...
%PY% -m pip install --upgrade pip -q >nul 2>&1
%PY% -m pip install -q -r requirements.txt pyinstaller
if errorlevel 1 ( echo   Package install failed - check your internet. & pause & exit /b 1 )

:: ---- 3. Build deej Studio.exe ----------------------------------------------
echo   [2/3] Building deej Studio.exe (takes a minute or two)...
%PY% -m PyInstaller --noconfirm --clean --log-level WARN ^
    --windowed --noupx --name "deej Studio" --icon icon.ico ^
    --version-file version_info.txt ^
    --hidden-import pycaw.pycaw --hidden-import pycaw.utils ^
    --hidden-import comtypes.stream --hidden-import win32timezone ^
    --hidden-import wmi --collect-submodules screen_brightness_control ^
    "deej Studio.pyw"
if errorlevel 1 ( echo   Building the exe failed - see the messages above. & pause & exit /b 1 )
copy /y icon.ico "dist\deej Studio\" >nul

:: ---- 4. Inno Setup (free) makes the installer ------------------------------
echo   [3/3] Making the installer...
call :find_iscc
if not defined ISCC (
    echo   Inno Setup isn't installed yet - installing it with winget...
    winget install -e --id JRSoftware.InnoSetup --scope user --accept-package-agreements --accept-source-agreements
    call :find_iscc
)
if not defined ISCC (
    winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
    call :find_iscc
)
if not defined ISCC (
    echo.
    echo   Couldn't find Inno Setup. Install it from https://jrsoftware.org/isdl.php
    echo   and run this file again.
    echo   ^(The app itself is already built in:  dist\deej Studio\deej Studio.exe^)
    pause & exit /b 1
)
"%ISCC%" /Q "installer\deej_studio.iss"
if errorlevel 1 ( echo   Making the installer failed. & pause & exit /b 1 )

echo.
echo   Done!  Your installer is:
echo      installer\Output\deej Studio Setup.exe
echo.
echo   Send that one file to anyone - they just double-click it.
explorer "installer\Output"
pause
exit /b 0

:find_iscc
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
exit /b 0

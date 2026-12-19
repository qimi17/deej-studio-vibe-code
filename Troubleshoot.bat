@echo off
title deej Studio - Troubleshoot
cd /d "%~dp0"
echo Running deej Studio with a visible window so you can see any errors...
echo (Quit deej Studio from its tray icon first if it's already open.)
echo.
set "PY=py"
where py >nul 2>&1 || set "PY=python"
%PY% "deej Studio.pyw"
echo.
echo ---- deej Studio stopped (code %errorlevel%) ----
echo Error log: %USERPROFILE%\.deej_studio\log.txt
echo.
pause

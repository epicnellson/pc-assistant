@echo off
REM PC Voice Assistant - Uninstall Startup
REM Removes the startup shortcut

set SHORTCUT_PATH=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PC Voice Assistant.lnk

if exist "%SHORTCUT_PATH%" (
    del "%SHORTCUT_PATH%"
    echo Startup shortcut removed.
    echo The assistant will no longer start automatically.
) else (
    echo Startup shortcut not found.
)

pause

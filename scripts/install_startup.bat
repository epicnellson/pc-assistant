@echo off
REM PC Voice Assistant - Install Startup
REM Creates a shortcut in the Windows Startup folder to run the assistant on login

set SHORTCUT_PATH=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PC Voice Assistant.lnk
set SCRIPT_DIR=%~dp0

echo Creating startup shortcut...

powershell -Command "$WshShell = New-Object -ComObject WScript.Shell; $Shortcut = $WshShell.CreateShortcut('%SHORTCUT_PATH%'); $Shortcut.TargetPath = 'cmd.exe'; $Shortcut.Arguments = '/c cd /d %SCRIPT_DIR%..\ && pythonw main.py'; $Shortcut.WorkingDirectory = '%SCRIPT_DIR%..'; $Shortcut.Description = 'PC Voice Assistant'; $Shortcut.Save()"

if %errorlevel%==0 (
    echo Startup shortcut created successfully!
    echo The assistant will start automatically when you log in.
) else (
    echo Failed to create startup shortcut.
)

pause

@echo off
REM PC Voice Assistant - Stop Script
REM Terminates any running instance of the assistant

taskkill /F /IM python.exe /FI "WINDOWTITLE eq PC Voice Assistant*" 2>nul
taskkill /F /IM pythonw.exe 2>nul

echo PC Voice Assistant stopped.
pause

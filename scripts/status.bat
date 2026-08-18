@echo off
REM PC Voice Assistant - Status Check
REM Shows if the assistant is running

echo Checking for PC Voice Assistant...
tasklist /FI "IMAGENAME eq python.exe" /FO LIST | findstr /C:"python.exe" >nul
if %errorlevel%==0 (
    echo Status: Running
    echo.
    tasklist /FI "IMAGENAME eq python.exe" /FO TABLE /NH | findstr python
) else (
    echo Status: Not running
)
echo.
echo Log file: %~dp0..\logs\assistant.log
if exist "%~dp0..\logs\assistant.log" (
    echo Log size:
    powershell -Command "(Get-Item '%~dp0..\logs\assistant.log').Length / 1MB"
    echo MB
)
pause

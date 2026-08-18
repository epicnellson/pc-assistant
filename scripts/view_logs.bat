@echo off
REM PC Voice Assistant - View Logs
REM Opens the log file in Notepad

set LOGFILE=%~dp0..\logs\assistant.log

if not exist "%LOGFILE%" (
    echo Log file not found: %LOGFILE%
    echo.
    echo Checking for log files...
    dir /b "%~dp0..\logs\*.log" 2>nul
    if %errorlevel% neq 0 (
        echo No log files found.
    )
    pause
    exit /b 1
)

notepad "%LOGFILE%"

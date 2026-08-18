@echo off
REM Download Vosk Model for PC Voice Assistant

echo Downloading Vosk model...
echo This may take several minutes depending on your internet speed.

powershell -Command "
$ErrorActionPreference = 'SilentlyContinue'
$url = 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'
$zipPath = 'models\vosk-model.zip'

# Remove old files
if (Test-Path 'models\vosk-model.zip') { Remove-Item 'models\vosk-model.zip' -Force }
if (Test-Path 'models\vosk-model-small-en-us-0.15') { Remove-Item 'models\vosk-model-small-en-us-0.15' -Recurse -Force }

# Download
Write-Host 'Downloading (this may take a few minutes)...'
$wc = New-Object System.Net.WebClient
$wc.DownloadFile($url, $zipPath)

# Extract
Write-Host 'Extracting...'
Expand-Archive -Path $zipPath -DestinationPath 'models' -Force

# Rename folder
$oldName = Get-ChildItem 'models' -Directory | Where-Object { $_.Name -like '*vosk*' }
if ($oldName) {
    Write-Host 'Renaming folder...'
    Rename-Item $oldName.FullName 'models\vosk-model-small-en-us-0.15'
}

# Cleanup
Remove-Item $zipPath -Force

Write-Host 'Done! Vosk model installed.'
"

pause

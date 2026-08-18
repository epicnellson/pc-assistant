$ErrorActionPreference = 'Stop'
$url = 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'
$zipPath = 'models\vosk-model.zip'

Write-Host "Downloading Vosk model from $url..."

if (Test-Path $zipPath) { 
    Remove-Item $zipPath -Force 
}
if (Test-Path 'models\vosk-model-en-us-0.22') { 
    Remove-Item 'models\vosk-model-en-us-0.22' -Recurse -Force 
}

$webClient = New-Object System.Net.WebClient
$webClient.DownloadFile($url, $zipPath)

Write-Host "Extracting..."
Expand-Archive -Path $zipPath -DestinationPath 'models' -Force

Write-Host "Model installed!"

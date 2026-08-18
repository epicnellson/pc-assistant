$url = 'https://alphacephei.com/vosk/models/vosk-model-en-us-0.22.zip'
$zipPath = 'models\vosk-model.zip'
$modelDir = 'models\vosk-model-en-us-0.22'

if (Test-Path $modelDir) {
    Write-Host "Vosk model already exists at $modelDir"
    exit 0
}

Write-Host "Downloading Vosk model from $url"
Write-Host "This may take a few minutes on slow connections..."

if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
}

try {
    Invoke-WebRequest -Uri $url -OutFile $zipPath -UseBasicParsing
} catch {
    Write-Host "WebRequest failed, trying with BITS..."
    Start-BitsTransfer -Source $url -Destination $zipPath
}

if (-not (Test-Path $zipPath)) {
    Write-Host "Download failed. Please download manually from:"
    Write-Host "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22.zip"
    Write-Host "Extract to: models\vsk-model-en-us-0.22"
    exit 1
}

Write-Host "Extracting..."
if (Test-Path $zipPath) {
    Expand-Archive -Path $zipPath -DestinationPath 'models' -Force
    Remove-Item $zipPath -Force
}

if (Test-Path $modelDir) {
    Write-Host "Done! Vosk model installed at $modelDir"
} else {
    Write-Host "Extraction may have created a different folder name."
    Write-Host "Please check the models directory."
    Get-ChildItem 'models' -Directory
}

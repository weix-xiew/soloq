# Prepares SoloQ to run from source: Python environment and a check for FFmpeg.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv (Join-Path $root '.venv') }
    else { python -m venv (Join-Path $root '.venv') }
    if ($LASTEXITCODE -or -not (Test-Path $python)) { throw 'Python 3.11 or newer is needed: https://www.python.org/downloads/' }
}
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r (Join-Path $root 'requirements.txt')
if ($LASTEXITCODE) { throw 'Installing the packages failed.' }

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    'FFmpeg was not found. SoloQ offers to download it when it is needed.'
}
'Ready. Start SoloQ with: .\.venv\Scripts\pythonw.exe -m soloq'

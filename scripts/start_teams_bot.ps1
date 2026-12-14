$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$botDir = Join-Path $root "teams-bot"
$py = "D:\sarathi-cache\envs\sarathi-teams\python.exe"

if (-not (Test-Path $py)) {
    throw "sarathi-teams environment not found at $py"
}

Write-Host "Starting Sarathi Teams Bot on 127.0.0.1:3978..."
$env:PYTHONPATH = $botDir
& $py -m app.main

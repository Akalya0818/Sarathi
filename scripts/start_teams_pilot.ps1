$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$pidDir = "D:\sarathi-cache\pids"
New-Item -ItemType Directory -Force -Path $pidDir | Out-Null

Write-Output "Starting Sarathi Teams Pilot stack (PostgreSQL + FastAPI :8000 + Teams Bot :3978)..."

# 1. PostgreSQL 16.15 (localhost:5432)
$pgData = "D:\sarathi-cache\pgdata"
$pgBin = "D:\sarathi-cache\envs\sarathi-db\Library\bin\pg_ctl.exe"
$pgStatus = & $pgBin -D $pgData status 2>&1
if ($LASTEXITCODE -ne 0) {
    & $pgBin -D $pgData -l "D:\sarathi-cache\pgdata\postgres.log" start
} else {
    Write-Output "PostgreSQL already running."
}

# 2. FastAPI RAG Backend (127.0.0.1:8000, single worker, private)
$ragPort = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $ragPort) {
    $ragProc = Start-Process -FilePath "D:\sarathi-cache\envs\sarathi-rag\python.exe" `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "1" `
        -WorkingDirectory (Join-Path $repoRoot "backend") `
        -WindowStyle Hidden -PassThru
    Set-Content (Join-Path $pidDir "rag-backend.pid") $ragProc.Id
    Write-Output "Started FastAPI RAG backend (PID $($ragProc.Id)) on 127.0.0.1:8000"
} else {
    Write-Output "FastAPI RAG backend already listening on 127.0.0.1:8000"
}

# 3. Authenticated Teams Bot (127.0.0.1:3978)
$botEnv = Join-Path $repoRoot "teams-bot\.env"
if (-not (Test-Path $botEnv)) {
    throw "teams-bot\.env is missing. Configure registered production credentials before starting pilot."
}
$botPort = Get-NetTCPConnection -LocalPort 3978 -State Listen -ErrorAction SilentlyContinue
if (-not $botPort) {
    $env:PYTHONPATH = "."
    $botProc = Start-Process -FilePath "D:\sarathi-cache\envs\sarathi-teams\python.exe" `
        -ArgumentList "-m", "app.main" `
        -WorkingDirectory (Join-Path $repoRoot "teams-bot") `
        -WindowStyle Hidden -PassThru
    Set-Content (Join-Path $pidDir "teams-bot.pid") $botProc.Id
    Write-Output "Started Teams Bot (PID $($botProc.Id)) on 127.0.0.1:3978"
} else {
    Write-Output "Teams Bot already listening on 127.0.0.1:3978"
}

Write-Output "Note: Start the approved HTTPS devtunnel separately only when authorized for Teams testing."

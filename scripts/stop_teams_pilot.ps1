$ErrorActionPreference = "Stop"

$pidDir = "D:\sarathi-cache\pids"

foreach ($name in @("teams-bot.pid", "rag-backend.pid")) {
    $pFile = Join-Path $pidDir $name
    if (Test-Path $pFile) {
        $procId = (Get-Content $pFile -Raw).Trim()
        if ($procId -match "^\d+$") {
            Stop-Process -Id ([int]$procId) -Force -ErrorAction SilentlyContinue
            Write-Output "Stopped $name (PID $procId)"
        }
        Remove-Item $pFile -Force -ErrorAction SilentlyContinue
    }
}

$pgData = "D:\sarathi-cache\pgdata"
$pgBin = "D:\sarathi-cache\envs\sarathi-db\Library\bin\pg_ctl.exe"
& $pgBin -D $pgData status 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    & $pgBin -D $pgData stop -m fast
    Write-Output "Stopped PostgreSQL cleanly."
}

$ErrorActionPreference = "Stop"

$conns = Get-NetTCPConnection -LocalPort 3978 -State Listen -ErrorAction SilentlyContinue
if (-not $conns) {
    Write-Host "No process listening on port 3978."
    exit 0
}

foreach ($c in $conns) {
    if ($c.OwningProcess -gt 0) {
        Write-Host "Stopping Teams bot process $($c.OwningProcess) on port 3978..."
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
Write-Host "Sarathi Teams bot stopped."

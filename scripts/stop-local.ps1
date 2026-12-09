<#
.SYNOPSIS
  Stop the local Veridrift API (:8000) and web app (:3000) started by start-local.ps1.
  Only processes listening on these two ports are stopped. Data (apps\api\var) is untouched.
#>
foreach ($port in 8000, 3000) {
  $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  if (-not $conns) { Write-Host "Nothing listening on :$port"; continue }
  foreach ($c in $conns) {
    $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
    if ($p) { Stop-Process -Id $p.Id -Force -Confirm:$false; Write-Host "Stopped $($p.ProcessName) (pid $($p.Id)) on :$port" }
  }
}

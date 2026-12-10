<#
.SYNOPSIS
  Start the complete Veridrift stack locally on Windows: FastAPI backend (:8000) + Next.js frontend (:3000).

.DESCRIPTION
  Opens the API and the web app in two separate PowerShell windows so their logs stay visible, waits until
  the API health check answers, then prints the local URLs. Run from anywhere:

    powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Setup   # first time: venv, pip, npm, build
    powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1          # afterwards
    powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Dev     # frontend with hot reload (next dev)

  Paper simulation only. No data is downloaded; import the labelled synthetic fixture or the official
  dataset from the Dataset & ingestion page (or: apps\api\.venv\Scripts\python.exe scripts\ingest.py --source fixture).
#>
param(
  [switch]$Setup,   # create the Python venv, install dependencies and build the frontend
  [switch]$Dev,     # run `next dev` instead of the production `next start`
  [switch]$Rebuild  # force `npm run build` before `next start`
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Api = Join-Path $Root "apps\api"
$Web = Join-Path $Root "apps\web"
$Py = Join-Path $Api ".venv\Scripts\python.exe"

function Test-Port([int]$Port) {
  [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

if ($Setup) {
  Write-Host "==> Python virtual environment (apps\api\.venv)" -ForegroundColor Cyan
  if (-not (Test-Path $Py)) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) { & py -3.13 -m venv (Join-Path $Api ".venv") } else { & python -m venv (Join-Path $Api ".venv") }
  }
  & $Py -m pip install --upgrade pip
  & $Py -m pip install -r (Join-Path $Api "requirements-dev.txt")
  if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
  Write-Host "==> Frontend dependencies (npm ci)" -ForegroundColor Cyan
  Push-Location $Web; try { npm ci; if ($LASTEXITCODE -ne 0) { throw "npm ci failed" } } finally { Pop-Location }
  $Rebuild = $true
}

if (-not (Test-Path $Py)) { throw "Python environment missing. Run once with -Setup." }
if (-not (Test-Path (Join-Path $Web "node_modules"))) { throw "Frontend dependencies missing. Run once with -Setup." }
if (-not (Test-Path (Join-Path $Root ".env"))) { Write-Host "(no .env found - using built-in local defaults; see .env.example)" -ForegroundColor DarkGray }

# ---- API ----
if (Test-Port 8000) {
  Write-Host "Port 8000 already in use - assuming the Veridrift API is running." -ForegroundColor Yellow
} else {
  Write-Host "==> Starting API on http://127.0.0.1:8000" -ForegroundColor Cyan
  $apiCmd = "Set-Location '$Api'; `$Host.UI.RawUI.WindowTitle = 'Veridrift API :8000'; & '.\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --timeout-keep-alive 75"
  Start-Process powershell -ArgumentList "-NoExit", "-Command", $apiCmd | Out-Null
}

$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
  try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -TimeoutSec 2
    if ($h.status -eq "ok") { $healthy = $true; break }
  } catch { Start-Sleep -Seconds 1 }
}
if (-not $healthy) { throw "The API did not become healthy within 60 s. Check the 'Veridrift API' window for errors." }
Write-Host ("    API healthy, datasets: {0}, LLM configured: {1}" -f $h.datasets, $h.llm.configured) -ForegroundColor Green

# ---- Web ----
if (Test-Port 3000) {
  Write-Host "Port 3000 already in use - assuming the Veridrift web app is running." -ForegroundColor Yellow
} else {
  if ($Dev) {
    $webCmd = "Set-Location '$Web'; `$Host.UI.RawUI.WindowTitle = 'Veridrift web :3000 (dev)'; npx next dev -p 3000"
  } else {
    if ($Rebuild -or -not (Test-Path (Join-Path $Web ".next\BUILD_ID"))) {
      Write-Host "==> Building the frontend (npm run build)" -ForegroundColor Cyan
      Push-Location $Web; try { npm run build; if ($LASTEXITCODE -ne 0) { throw "frontend build failed" } } finally { Pop-Location }
    }
    $webCmd = "Set-Location '$Web'; `$Host.UI.RawUI.WindowTitle = 'Veridrift web :3000'; npx next start -p 3000"
  }
  Write-Host "==> Starting web app on http://localhost:3000" -ForegroundColor Cyan
  Start-Process powershell -ArgumentList "-NoExit", "-Command", $webCmd | Out-Null
}

Write-Host ""
Write-Host "Veridrift is starting:" -ForegroundColor Green
Write-Host "  App       http://localhost:3000"
Write-Host "  API       http://127.0.0.1:8000/api/v1/health"
Write-Host "  API docs  http://127.0.0.1:8000/docs"
if ($h.datasets -eq 0) { Write-Host "  No dataset yet: open the app and import one on 'Dataset & ingestion'." -ForegroundColor Yellow }
Write-Host "Stop everything with: powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1"

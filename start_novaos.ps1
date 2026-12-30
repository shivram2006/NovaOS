<#
.SYNOPSIS
  Starts NOVAOS backend (FastAPI on 127.0.0.1:8000) and frontend (Vite on 127.0.0.1:5173)
  in the `local` profile without requiring Docker or Redis.
#>
param(
    [switch]$Reload
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "Virtual environment not found at $VenvPython. Create it with Python 3.11 and install requirements.lock."
}

$FrontendDir = Join-Path $Root "frontend"
$NodeModules = Join-Path $FrontendDir "node_modules"
if (-not (Test-Path $NodeModules)) {
    throw "Frontend dependencies not found at $NodeModules. Run 'npm ci' inside frontend/."
}

$env:NOVAOS_PROFILE = "local"
$env:NOVAOS_HOST = "127.0.0.1"
$env:NOVAOS_PORT = "8000"

$BackendArgs = @("-m", "uvicorn", "backend.api.main:app", "--host", "127.0.0.1", "--port", "8000")
if ($Reload) {
    $BackendArgs += "--reload"
}

Write-Host "Starting NOVAOS backend at http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath $VenvPython -ArgumentList $BackendArgs -WorkingDirectory $Root -PassThru -NoNewWindow

Write-Host "Starting NOVAOS frontend at http://127.0.0.1:5173 ..." -ForegroundColor Cyan
$FrontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $FrontendDir -PassThru -NoNewWindow

Write-Host "NOVAOS is running. Press Ctrl+C to stop both services." -ForegroundColor Green

try {
    while (-not $BackendProc.HasExited -and -not $FrontendProc.HasExited) {
        Start-Sleep -Milliseconds 500
    }
    if ($BackendProc.HasExited) {
        Write-Warning "Backend exited with code $($BackendProc.ExitCode)."
    }
    if ($FrontendProc.HasExited) {
        Write-Warning "Frontend exited with code $($FrontendProc.ExitCode)."
    }
} finally {
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Write-Host "Stopping backend (PID $($BackendProc.Id))..."
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($FrontendProc -and -not $FrontendProc.HasExited) {
        Write-Host "Stopping frontend (PID $($FrontendProc.Id))..."
        & taskkill.exe /T /F /PID $FrontendProc.Id *> $null
    }
}

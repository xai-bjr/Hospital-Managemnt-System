$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ManageDir = Join-Path $RepoRoot "him-lan"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "The virtual environment is missing. Run .\scripts\setup_windows.ps1 first."
}
if (-not (Test-Path (Join-Path $RepoRoot ".env"))) {
    throw ".env is missing. Run .\scripts\setup_windows.ps1 first."
}

Push-Location $ManageDir
try {
    & $VenvPython manage.py check
    if ($LASTEXITCODE -ne 0) { throw "Django system check failed." }

    Write-Host "HIMS is available at http://127.0.0.1:8000/ (local device only)." -ForegroundColor Green
    Write-Host "Press Ctrl+C in this window to stop the server."
    & $VenvPython manage.py runserver 127.0.0.1:8000
    if ($LASTEXITCODE -ne 0) { throw "Django development server exited with an error." }
}
finally {
    Pop-Location
}

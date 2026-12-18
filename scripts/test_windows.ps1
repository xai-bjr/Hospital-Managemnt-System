$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ManageDir = Join-Path $RepoRoot "him-lan"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "The virtual environment is missing. Run .\scripts\setup_windows.ps1 first."
}

Push-Location $ManageDir
try {
    & $VenvPython manage.py check
    if ($LASTEXITCODE -ne 0) { throw "Django system check failed." }

    & $VenvPython manage.py makemigrations --check --dry-run
    if ($LASTEXITCODE -ne 0) { throw "Migration consistency check failed." }

    & $VenvPython manage.py migrate --check
    if ($LASTEXITCODE -ne 0) { throw "Database migration check failed." }

    & $VenvPython manage.py test --verbosity 2
    if ($LASTEXITCODE -ne 0) { throw "Automated test suite failed." }

    & $VenvPython -m compileall -q .
    if ($LASTEXITCODE -ne 0) { throw "Python compilation failed." }

    & $VenvPython ..\scripts\test_backup_restore.py
    if ($LASTEXITCODE -ne 0) { throw "Backup/restore smoke test failed." }
}
finally {
    Pop-Location
}

Write-Host "All local HIMS test commands passed." -ForegroundColor Green

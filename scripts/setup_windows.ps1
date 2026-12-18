param(
    [switch]$SkipTests,
    [switch]$SkipDemoData
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ManageDir = Join-Path $RepoRoot "him-lan"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$EnvFile = Join-Path $RepoRoot ".env"

Write-Host "HIMS local Windows setup" -ForegroundColor Cyan
Write-Host "Repository: $RepoRoot"

if (-not (Test-Path $VenvPython)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $SupportsVersion = & py -3 -c "import sys; print(sys.version_info >= (3, 12))"
        if ($SupportsVersion -ne "True") {
            throw "Python 3.12 or newer is required. Install Python 3.12+ and rerun this script."
        }
        & py -3 -m venv (Join-Path $RepoRoot ".venv")
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $SupportsVersion = & python -c "import sys; print(sys.version_info >= (3, 12))"
        if ($SupportsVersion -ne "True") {
            throw "Python 3.12 or newer is required. Install Python 3.12+ and rerun this script."
        }
        & python -m venv (Join-Path $RepoRoot ".venv")
    }
    else {
        throw "Python was not found. Install Python 3.12+ and enable the Python launcher or PATH entry."
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Python virtual environment." }
}

$VenvSupportsVersion = & $VenvPython -c "import sys; print(sys.version_info >= (3, 12))"
if ($VenvSupportsVersion -ne "True") {
    throw "The existing .venv does not use Python 3.12+. Remove the .venv folder and rerun setup."
}

Write-Host "Installing Python dependencies..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $VenvPython -m pip install -r (Join-Path $RepoRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $RepoRoot ".env.example") $EnvFile
}

$Text = [System.IO.File]::ReadAllText($EnvFile)
if ($Text.Contains("replace-this-with-a-unique-random-secret")) {
    $Secret = & $VenvPython -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
    if ($LASTEXITCODE -ne 0 -or -not $Secret) { throw "Could not generate the local Django secret key." }
    $Text = $Text.Replace("replace-this-with-a-unique-random-secret", $Secret.Trim())
    $Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($EnvFile, $Text, $Utf8NoBom)
    Write-Host "Created or repaired the local placeholder secret key."
}
else {
    Write-Host "Existing .env and its secret are preserved." -ForegroundColor Yellow
}

Push-Location $ManageDir
try {
    Write-Host "Applying database migrations..." -ForegroundColor Cyan
    & $VenvPython manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) { throw "Database migrations failed." }

    & $VenvPython manage.py setup_hims_roles
    if ($LASTEXITCODE -ne 0) { throw "Role provisioning failed." }

    if (-not $SkipDemoData) {
        & $VenvPython manage.py load_hims_demo_data
        if ($LASTEXITCODE -ne 0) { throw "Synthetic demo data loading failed." }
    }

    & $VenvPython manage.py check
    if ($LASTEXITCODE -ne 0) { throw "Django system check failed." }

    & $VenvPython manage.py makemigrations --check --dry-run
    if ($LASTEXITCODE -ne 0) { throw "Model/migration consistency check failed." }

    if (-not $SkipTests) {
        & $VenvPython manage.py test
        if ($LASTEXITCODE -ne 0) { throw "Automated tests failed." }
    }
}
finally {
    Pop-Location
}

$CreateAdmin = Read-Host "Create a local administrator account now? [y/N]"
if ($CreateAdmin -match "^(y|yes)$") {
    Push-Location $ManageDir
    try {
        & $VenvPython manage.py createsuperuser
        if ($LASTEXITCODE -ne 0) { throw "Superuser creation failed." }
    }
    finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Start the server with: .\scripts\run_windows.ps1"
Write-Host "Use fictional records only. Do not enter real patient information."

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "`n=== Student Compass setup ===" -ForegroundColor Cyan

# Find Python 3.12 explicitly; do not use Python 3.14 because the bundled
# scikit-learn 1.7.2 model/runtime contract is pinned to that release.
$py312 = $null
try {
    $candidate = (& py -3.12 -c "import sys; print(sys.executable)" 2>$null)
    if ($LASTEXITCODE -eq 0 -and $candidate) { $py312 = $candidate.Trim() }
} catch {}

if (-not $py312) {
    Write-Host "Python 3.12 was not found." -ForegroundColor Yellow
    Write-Host "Install Python 3.12 (64-bit), then reopen PowerShell."
    Write-Host "You can install it from https://www.python.org/downloads/release/python-31210/"
    Read-Host "Press Enter to close"
    exit 1
}

Write-Host "Using: $py312" -ForegroundColor Green
$venv = Join-Path $ProjectRoot ".venv312"
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) {
    & $py312 -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Python 3.12 virtual environment." }
}

$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }

& $python -m pip install -r (Join-Path $ProjectRoot "backend\requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed. Read the pip error above." }

$envFile = Join-Path $ProjectRoot "backend\.env"
$envText = Get-Content $envFile -Raw
if ($envText -match "YOUR_MYSQL_PASSWORD") {
    Write-Host "`nIMPORTANT: Edit backend\.env and replace YOUR_MYSQL_PASSWORD with your MySQL root password." -ForegroundColor Yellow
    Write-Host "Also make sure MySQL Server is running and database/schema.sql has been executed in MySQL Workbench."
    notepad $envFile
    Read-Host "After saving backend\.env and starting MySQL, press Enter to launch"
}

Write-Host "`nStarting Student Compass at http://127.0.0.1:8000 ..." -ForegroundColor Green
Set-Location (Join-Path $ProjectRoot "backend")
& $python app.py

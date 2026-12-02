$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "== Telegram Forwarder Phase 4: Setup ==" -ForegroundColor Cyan
try {
    $pythonVersion = & py -3.13 --version 2>&1
    Write-Host "Found $pythonVersion"
} catch {
    Write-Host "Python 3.13 was not found." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..."
    & py -3.13 -m venv .venv
}
Write-Host "Upgrading pip & installing Phase 4 dependencies..."
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env file." -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force -Path "data" | Out-Null
Write-Host "Setup completed successfully!" -ForegroundColor Green

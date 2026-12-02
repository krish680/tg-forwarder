$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) { throw "Virtual environment missing. Run .\setup.ps1 first." }
Write-Host "Starting Web Dashboard at http://127.0.0.1:8080/dashboard" -ForegroundColor Green
& .\.venv\Scripts\python.exe -m app.main

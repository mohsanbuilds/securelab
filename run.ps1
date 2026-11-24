# SecureLab Server Runner
Set-Location -Path $PSScriptRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "Starting SecureLab Development Server..." -ForegroundColor Green
Write-Host "Database: PostgreSQL (civicdesk_lab_dev)" -ForegroundColor Yellow
Write-Host "URL: http://127.0.0.1:8000/" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

if (-not (Test-Path ".\venv\Scripts\python.exe")) {
    Write-Host "[ERROR] Virtual environment not found in .\venv" -ForegroundColor Red
    pause
    exit 1
}

& ".\venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000


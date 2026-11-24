@echo off
title SecureLab Server
cd /d "%~dp0"

echo ===================================================
echo Starting SecureLab Development Server...
echo Database: PostgreSQL (civicdesk_lab_dev)
echo URL: http://127.0.0.1:8000/
echo ===================================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found in %~dp0venv
    pause
    exit /b 1
)

.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
pause


# Runs all automated checks that currently exist.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== Backend tests =="
& ".\.venv\Scripts\python.exe" -m pytest

Write-Host ""
Write-Host "== Backend lint =="
& ".\.venv\Scripts\python.exe" -m ruff check backend

Write-Host ""
Write-Host "== Frontend typecheck =="
Push-Location frontend
try {
    & npm run typecheck
    Write-Host ""
    Write-Host "== Frontend production build =="
    & npm run build
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "All checks completed."

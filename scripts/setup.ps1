# Creates the local development environment.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "AEGIS setup"
Write-Host "------------"

$pythonVersion = & py --version 2>&1
Write-Host "Python: $pythonVersion"
$nodeVersion = & node --version
Write-Host "Node:   $nodeVersion"

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..."
    & py -m venv .venv
}

Write-Host "Installing backend dependencies..."
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip setuptools wheel | Out-Null
& ".\.venv\Scripts\python.exe" -m pip install -e ".[dev]"

Write-Host "Installing frontend dependencies..."
Push-Location frontend
try {
    & npm install --no-fund --no-audit
} finally {
    Pop-Location
}

Write-Host "Generating application icons..."
& ".\.venv\Scripts\python.exe" scripts\generate_icon.py
Push-Location frontend
try {
    & npx tauri icon src-tauri\icons\source.png | Out-Null
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Setup complete. Next:"
Write-Host "  scripts\test.ps1    run backend and frontend checks"
Write-Host "  scripts\dev.ps1     start backend + desktop shell"
Write-Host ""
Write-Host "Optional: provision the local embedding model for semantic search:"
Write-Host "  .\.venv\Scripts\aegis-provision-embedding-model.exe --download"
Write-Host ""
Write-Host "Optional: build the packaged desktop installer (backend sidecar + NSIS):"
Write-Host "  scripts\package.ps1"

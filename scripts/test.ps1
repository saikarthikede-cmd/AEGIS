# Runs all automated checks that currently exist.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== Backend tests =="
& ".\.venv\Scripts\python.exe" -m pytest --cov=backend/app --cov-report=term --cov-fail-under=85

Write-Host ""
Write-Host "== Backend lint =="
& ".\.venv\Scripts\python.exe" -m ruff check backend

Write-Host ""
Write-Host "== Frontend typecheck =="
Push-Location frontend
try {
    & npm run typecheck
    Write-Host ""
    Write-Host "== Frontend lint (ESLint) =="
    & npm run lint
    Write-Host ""
    Write-Host "== Frontend unit tests =="
    & npm run test
    Write-Host ""
    Write-Host "== Frontend production build =="
    & npm run build
    Write-Host ""
    Write-Host "== Frontend performance + a11y budgets (Lighthouse) =="
    if (Test-Path "node_modules\@lhci\cli") {
        & npm run lighthouse
    } else {
        Write-Host "Skipped: Lighthouse CI not installed (npm ci to enable)."
    }
    Write-Host ""
    Write-Host "== Desktop browser E2E + axe accessibility =="
    & npx playwright install chromium
    & npm run e2e
    Write-Host ""
    Write-Host "== UI -> real backend integration E2E =="
    & npm run e2e:integration
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "== Rust shell (cargo check) =="
$cargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if (Test-Path (Join-Path $cargoBin "cargo.exe")) {
    $env:PATH = "$cargoBin;$env:PATH"
}
Push-Location frontend\src-tauri
try {
    & cargo check --locked
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "== Dependency audit =="
& ".\.venv\Scripts\python.exe" -m pip_audit --progress-spinner off --skip-editable
Push-Location frontend
try {
    & npm audit --omit=dev --audit-level=high
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "All checks completed."

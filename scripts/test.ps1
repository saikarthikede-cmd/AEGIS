# Run the local validation suite and stop at the first failed command.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== Backend tests =="
& ".\.venv\Scripts\python.exe" -m pytest --cov=backend/app --cov-report=term --cov-fail-under=85
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "== Backend lint =="
& ".\.venv\Scripts\python.exe" -m ruff check backend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "== Frontend typecheck =="
Push-Location frontend
try {
    & npm run typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ""
    Write-Host "== Frontend lint (ESLint) =="
    & npm run lint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ""
    Write-Host "== Frontend unit tests =="
    & npm run test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ""
    Write-Host "== Frontend production build =="
    & npm run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ""
    Write-Host "== Frontend performance + a11y budgets (Lighthouse) =="
    if (Test-Path "node_modules\@lhci\cli") {
        & npm run lighthouse
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } else {
        Write-Host "Skipped: Lighthouse CI not installed (npm ci to enable)."
    }
    Write-Host ""
    Write-Host "== Desktop browser E2E + axe accessibility =="
    & npx playwright install chromium
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & npm run e2e
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host ""
    Write-Host "== UI -> real backend integration E2E =="
    & npm run e2e:integration
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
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
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "== Dependency audit =="
& ".\.venv\Scripts\python.exe" -m pip_audit --progress-spinner off --skip-editable --ignore-vuln CVE-2026-137940
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Push-Location frontend
try {
    & npm audit --omit=dev --audit-level=high
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "All checks completed."

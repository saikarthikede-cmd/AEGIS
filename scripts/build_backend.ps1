# Builds the Python backend into a PyInstaller onedir bundle.
#
# Output: packaging\dist\aegis-backend\aegis-backend.exe (+ dependencies)
# Run before `npm run tauri build`; scripts\package.ps1 does both in order.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python virtual environment not found. Run scripts\setup.ps1 first."
}

Write-Host "Installing pinned packaging dependencies..."
& $python -m pip install --quiet --requirement packaging\requirements.txt
$dependencyExit = $LASTEXITCODE
if ($dependencyExit -ne 0) {
    throw "Could not install packaging dependencies (exit $dependencyExit)"
}

# Bundle the local embedding model so an installed app can search offline.
# Fill packaging\model-cache once (network), then always hash-verify it. A failed
# verification aborts the build: a corrupt model must never be shipped.
$modelCache = Join-Path $root "packaging\model-cache"
if (-not (Test-Path $modelCache)) {
    Write-Host "Provisioning embedding model into packaging\model-cache (one-time download)..."
    $env:PYTHONPATH = Join-Path $root "backend"
    & $python -c "from pathlib import Path; from app.local_intelligence.model_provisioning import provision_model; provision_model(Path(r'$modelCache'))"
    $provisionExit = $LASTEXITCODE
    if ($provisionExit -ne 0) {
        throw "Model provisioning failed (exit $provisionExit)"
    }
} else {
    Write-Host "Reusing existing packaging\model-cache."
}

Write-Host "Verifying model snapshot hashes..."
$env:PYTHONPATH = Join-Path $root "backend"
& $python -c "from pathlib import Path; from app.local_intelligence.model_provisioning import verify_model_snapshot; verify_model_snapshot(Path(r'$modelCache'))"
$verifyExit = $LASTEXITCODE
if ($verifyExit -ne 0) {
    throw "Model snapshot verification failed (exit $verifyExit). Delete packaging\model-cache and rebuild."
}

Write-Host "Building backend sidecar..."
& $python -m PyInstaller --noconfirm --clean `
    --distpath packaging\dist --workpath packaging\build `
    packaging\aegis_backend.spec
$buildExit = $LASTEXITCODE
if ($buildExit -ne 0) {
    throw "PyInstaller failed (exit $buildExit)"
}

$exe = Join-Path $root "packaging\dist\aegis-backend\aegis-backend.exe"
if (-not (Test-Path $exe)) {
    throw "Backend sidecar was not produced at $exe"
}

Write-Host ""
Write-Host "Backend sidecar built: $exe"

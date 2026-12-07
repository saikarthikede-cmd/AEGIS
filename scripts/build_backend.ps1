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

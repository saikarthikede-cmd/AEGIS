# Builds the full AEGIS desktop installer.
#
# Steps:
#   1. Build the Python backend sidecar (PyInstaller onedir bundle).
#   2. Build the frontend and package the Tauri NSIS installer, which embeds the
#      sidecar as a resource.
#
# The resulting installer bundles the backend and the local embedding model, so
# an installed build starts the backend itself with a per-launch token (see
# frontend/src-tauri/src/lib.rs) and can search offline. build_backend.ps1 fills
# and hash-verifies packaging\model-cache before packaging it.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Tauri shells out to `cargo`; make sure the Rust toolchain is discoverable even
# when it is not on the machine PATH (common in fresh developer shells).
$cargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if (Test-Path (Join-Path $cargoBin "cargo.exe")) {
    $env:PATH = "$cargoBin;$env:PATH"
}

# Bake the checked-out version and commit into the Tauri executable. The
# packaged backend sidecar inherits these values from the launcher at runtime.
$versionLine = Select-String -Path (Join-Path $root "pyproject.toml") -Pattern '^version\s*=\s*"([^"]+)"' |
    Select-Object -First 1
if (-not $versionLine) { throw "Could not read version from pyproject.toml" }
$env:AEGIS_BUILD_VERSION = $versionLine.Matches[0].Groups[1].Value
$env:AEGIS_BUILD_COMMIT = (git rev-parse --short HEAD).Trim()

Write-Host "== 1/2 Backend sidecar =="
& "$PSScriptRoot\build_backend.ps1"
$backendBuildExit = $LASTEXITCODE
if ($backendBuildExit -ne 0) { throw "Backend sidecar build failed (exit $backendBuildExit)" }

Write-Host ""
Write-Host "== 2/2 Desktop installer =="
Push-Location frontend
$previousPreference = $ErrorActionPreference
try {
    # Tauri emits informational progress to stderr. PowerShell 7 can treat that
    # native stderr stream as a terminating error under Stop; use the exit code
    # as the actual build result instead.
    $ErrorActionPreference = "Continue"
    & npm run tauri build
    $tauriBuildExit = $LASTEXITCODE
    if ($tauriBuildExit -ne 0) { throw "Tauri build failed (exit $tauriBuildExit)" }
} finally {
    $ErrorActionPreference = $previousPreference
    Pop-Location
}

Write-Host ""
Write-Host "Installer produced under frontend\src-tauri\target\release\bundle\nsis\"

# Produce a releasable unsigned installer plus a published SHA-256 checksum.
#
# AEGIS ships as an unsigned NSIS installer; integrity is established by the
# published SHA-256, not code signing (owner decision 2026-12-08). This script
# builds the installer (unless -SkipBuild), then writes SHA256SUMS.txt and a
# release manifest next to it under artifacts\release\.
#
#   powershell -ExecutionPolicy Bypass -File scripts\release.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\release.ps1 -SkipBuild
#
# Publisher note: distribute the installer and SHA256SUMS.txt together; users
# verify with:  Get-FileHash .\AEGIS_0.1.0_x64-setup.exe -Algorithm SHA256

param(
    [switch]$SkipBuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\common.ps1"
$root = Get-RepoRoot
Set-Location $root

$nsisDir = Join-Path $root "frontend\src-tauri\target\release\bundle\nsis"
$releaseDir = Join-Path $root "release"

if (-not $SkipBuild) {
    Write-Host "== Building installer =="
    & "$PSScriptRoot\package.ps1"
    if ($LASTEXITCODE -ne 0) { throw "package.ps1 failed (exit $LASTEXITCODE)" }
}

$installer = Get-ChildItem -Path $nsisDir -Filter "*-setup.exe" -ErrorAction SilentlyContinue |
    Select-Object -First 1
if (-not $installer) {
    throw "No installer found under $nsisDir. Run scripts\package.ps1 first."
}

New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null

$hash = (Get-FileHash -Path $installer.FullName -Algorithm SHA256).Hash
$sumsPath = Join-Path $releaseDir "SHA256SUMS.txt"
"$hash  $($installer.Name)" | Set-Content -Path $sumsPath -Encoding ascii

$commit = (git rev-parse HEAD).Trim()
# Untracked review notes/artifacts do not participate in the build. Report only
# tracked or staged source changes as dirty, so an unrelated pre-existing user file
# does not make a reproducible installer appear to have uncommitted build inputs.
git diff --quiet -- . ':(exclude)release/SHA256SUMS.txt' ':(exclude)release/release-manifest.json'
$dirty = $LASTEXITCODE -ne 0
git diff --cached --quiet -- . ':(exclude)release/SHA256SUMS.txt' ':(exclude)release/release-manifest.json'
if ($LASTEXITCODE -ne 0) { $dirty = $true }
$dirtyLabel = if ($dirty) { "true" } else { "false" }
$manifest = [ordered]@{
    product          = "AEGIS"
    version          = "0.1.0"
    channel          = "limited-pilot"
    platform         = "windows-x64"
    signed           = $false
    installer        = $installer.Name
    installer_bytes  = $installer.Length
    sha256           = $hash
    commit           = $commit
    working_tree_dirty = $dirtyLabel
    built_at         = (Get-Date).ToUniversalTime().ToString("o")
}
$manifestPath = Join-Path $releaseDir "release-manifest.json"
$manifest | ConvertTo-Json | Set-Content -Path $manifestPath -Encoding utf8

Write-Host ""
Write-Host "Installer: $($installer.FullName)"
Write-Host "SHA-256:   $hash"
Write-Host "Sums:      $sumsPath"
Write-Host "Manifest:  $manifestPath"
Write-Host ""
Write-Host "Publish the installer together with SHA256SUMS.txt. Unsigned: Windows SmartScreen"
Write-Host "will warn on first run; that is expected for this pilot (see docs/DEPLOYMENT.md)."

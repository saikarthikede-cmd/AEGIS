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
# verify with:  Get-FileHash .\AEGIS_<version>_x64-setup.exe -Algorithm SHA256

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
$tauriConfig = Get-Content (Join-Path $root "frontend\src-tauri\tauri.conf.json") -Raw |
    ConvertFrom-Json
$installerName = "$($tauriConfig.productName)_$($tauriConfig.version)_x64-setup.exe"
$installerPath = Join-Path $nsisDir $installerName
if (-not (Test-Path $installerPath)) {
    throw "Expected installer not found at $installerPath. Run scripts\package.ps1 first."
}
$installer = Get-Item $installerPath

if (-not $SkipBuild) {
    Write-Host "== Building installer =="
    & "$PSScriptRoot\package.ps1"
    if ($LASTEXITCODE -ne 0) { throw "package.ps1 failed (exit $LASTEXITCODE)" }
}

$installer = Get-Item -Path $installerPath

New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null

$hash = (Get-FileHash -Path $installer.FullName -Algorithm SHA256).Hash
$sumsPath = Join-Path $releaseDir "SHA256SUMS.txt"
"$hash  $($installer.Name)" | Set-Content -Path $sumsPath -Encoding ascii

$commit = (git rev-parse HEAD).Trim()
# Single source of truth for the version: read it from pyproject.toml rather than
# hardcoding, so the manifest can never drift from the build (see app/version.py).
$versionLine = Select-String -Path (Join-Path $root "pyproject.toml") -Pattern '^version\s*=\s*"([^"]+)"' |
    Select-Object -First 1
if (-not $versionLine) { throw "Could not read version from pyproject.toml" }
$version = $versionLine.Matches[0].Groups[1].Value
# Exclude only the generated manifest/checksum themselves; all other staged,
# modified, and untracked files are part of the reported working-tree state.
$statusLines = @(git status --porcelain=v1 --untracked-files=all)
$sourceStatus = @($statusLines | Where-Object {
    $_ -notmatch '^\?\? release[\\/](SHA256SUMS\.txt|release-manifest\.json)$' -and
    $_ -notmatch '^.. release[\\/](SHA256SUMS\.txt|release-manifest\.json)$'
})
$dirtyLabel = if ($sourceStatus.Count -gt 0) { "true" } else { "false" }
$manifest = [ordered]@{
    product          = "AEGIS"
    version          = $version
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

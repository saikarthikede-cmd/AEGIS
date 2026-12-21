# Install, launch, verify, and uninstall the NSIS package in an isolated per-user
# directory. Safe to rerun; does not touch the normal %LOCALAPPDATA%\AEGIS data.
#
# Build the installer first with scripts\package.ps1, then run this script.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
# Resolve the exact installer version from Tauri's config, so an older stale
# installer left beside a newly built one can never be smoke-tested by accident.
$tauriConfig = Get-Content (Join-Path $root "frontend\src-tauri\tauri.conf.json") -Raw |
    ConvertFrom-Json
$installerName = "$($tauriConfig.productName)_$($tauriConfig.version)_x64-setup.exe"
$installer = Join-Path $root "frontend\src-tauri\target\release\bundle\nsis\$installerName"
if (-not (Test-Path $installer)) {
    throw "Installer not found at $installer. Run scripts\package.ps1 first."
}

$smokeRoot = Join-Path $env:LOCALAPPDATA "Temp\opencode\AEGIS-smoke-install"
$dataDir = Join-Path $env:LOCALAPPDATA "Temp\opencode\AEGIS-smoke-data"
$logRoot = Join-Path $env:LOCALAPPDATA "Temp\opencode"
$appExe = Join-Path $smokeRoot "AEGIS.exe"
$uninstaller = Join-Path $smokeRoot "uninstall.exe"
$stdout = Join-Path $logRoot "aegis-installed-smoke.out"
$stderr = Join-Path $logRoot "aegis-installed-smoke.err"
$base = "http://127.0.0.1:8765/api/v1"
$app = $null

New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
foreach ($path in @($smokeRoot, $dataDir)) {
    if (Test-Path $path) { Remove-Item -Recurse -Force $path }
}

try {
    Write-Host "Installing into isolated directory: $smokeRoot"
    $install = Start-Process -FilePath $installer -ArgumentList @("/S", "/D=$smokeRoot") -Wait -PassThru
    if ($install.ExitCode -ne 0) { throw "NSIS installer failed (exit $($install.ExitCode))" }
    if (-not (Test-Path $appExe)) { throw "Installed AEGIS.exe not found at $appExe" }

    # Isolate persistent state from the normal user data directory.
    $env:AEGIS_DATA_DIR = $dataDir
    $env:AEGIS_EXTERNAL_EGRESS_ENABLED = "false"
    $app = Start-Process -FilePath $appExe -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $health = $null
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $health = Invoke-RestMethod "$base/health" -TimeoutSec 2
            break
        } catch {
            if ($app.HasExited) { throw "Installed AEGIS exited with code $($app.ExitCode)" }
            Start-Sleep -Seconds 2
        }
    }
    if (-not $health) {
        Get-Content $stdout -ErrorAction SilentlyContinue
        Get-Content $stderr -ErrorAction SilentlyContinue | Select-Object -Last 30
        throw "Installed backend did not become healthy"
    }
    if ($health.status -ne "ok") { throw "Installed backend health was '$($health.status)'" }
    Write-Host "Installed backend health: $($health.status)"
    $expectedVersion = $tauriConfig.version
    $expectedCommit = (git rev-parse --short HEAD).Trim()
    if ($health.version -ne $expectedVersion) {
        throw "Installed version mismatch: expected $expectedVersion, got $($health.version)"
    }
    if ($health.commit -ne $expectedCommit) {
        throw "Installed commit mismatch: expected $expectedCommit, got $($health.commit)"
    }
    Write-Host "Installed build identity: version=$($health.version) commit=$($health.commit)"

    $unauthCode = (& curl.exe -s -o NUL -w "%{http_code}" "$base/workspaces")
    if ($unauthCode -ne "401") {
        throw "Expected unauthenticated workspace request to return 401; got $unauthCode"
    }
    Write-Host "Unauthenticated workspace request: 401 (expected)"

    $devToken = Join-Path $dataDir "secrets\dev_token.txt"
    if (Test-Path $devToken) { throw "SECURITY FAILURE: packaged launch wrote a plaintext dev token" }

    Write-Host "INSTALLED APP SMOKE PASSED"
} finally {
    if ($app -and -not $app.HasExited) {
        & taskkill /PID $app.Id /T /F 2>&1 | Out-Null
    }
    Get-Process aegis-backend -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($smokeRoot, [StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -ErrorAction SilentlyContinue

    if (Test-Path $uninstaller) {
        $remove = Start-Process -FilePath $uninstaller -ArgumentList "/S" -Wait -PassThru
        if ($remove.ExitCode -ne 0) { Write-Warning "NSIS uninstaller returned $($remove.ExitCode)" }
    }

    Remove-Item Env:AEGIS_DATA_DIR -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_EXTERNAL_EGRESS_ENABLED -ErrorAction SilentlyContinue
    foreach ($path in @($smokeRoot, $dataDir)) {
        if (Test-Path $path) { Remove-Item -Recurse -Force $path -ErrorAction SilentlyContinue }
    }
}

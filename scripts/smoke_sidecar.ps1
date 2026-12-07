# Smoke-tests the packaged backend sidecar in isolation.
#
# Starts packaging\dist\aegis-backend\aegis-backend.exe on an unused loopback
# port with a temporary data directory and a shell-style AEGIS_API_TOKEN, then
# verifies /health is reachable and that the token gates other routes. Does not
# touch %LOCALAPPDATA%\AEGIS and does not contact any provider.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$exe = Join-Path $root "packaging\dist\aegis-backend\aegis-backend.exe"
if (-not (Test-Path $exe)) {
    throw "Sidecar not found at $exe. Run scripts\build_backend.ps1 first."
}

$dataDir = Join-Path $root "artifacts\sidecar-smoke"
if (Test-Path $dataDir) { Remove-Item -Recurse -Force $dataDir }

$port = 8767
$token = "smoke-test-token-0123456789abcdef0123456789"
$base = "http://127.0.0.1:$port/api/v1"

$env:AEGIS_DATA_DIR = $dataDir
$env:AEGIS_PORT = "$port"
$env:AEGIS_ENVIRONMENT = "production"
$env:AEGIS_DEV_MODE = "false"
$env:AEGIS_API_TOKEN = $token

Write-Host "Starting packaged backend on $base"
$logOut = Join-Path $root "artifacts\sidecar-smoke.out"
$logErr = Join-Path $root "artifacts\sidecar-smoke.err"
New-Item -ItemType Directory -Force -Path (Join-Path $root "artifacts") | Out-Null
$backend = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $logOut -RedirectStandardError $logErr

try {
    $healthy = $false
    for ($i = 0; $i -lt 120; $i++) {
        try {
            $health = Invoke-RestMethod "$base/health" -TimeoutSec 2
            $healthy = $true
            break
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $healthy) { throw "Packaged backend did not become healthy" }

    Write-Host "Health: $($health.status) / mode=$($health.operating_mode) / db=$($health.checks.database) / keyring=$($health.checks.keyring)"
    if ($health.status -ne "ok") { throw "Packaged backend reported degraded" }

    # Authenticated route works with the shell-provided token.
    $headers = @{ "X-AEGIS-Token" = $token }
    $workspace = Invoke-RestMethod -Method Post -Uri "$base/workspaces" `
        -Headers $headers -ContentType "application/json" `
        -Body '{"name":"Sidecar Smoke"}'
    Write-Host "Workspace created through sidecar: $($workspace.id)"

    # Missing token is rejected.
    try {
        Invoke-RestMethod "$base/workspaces" -TimeoutSec 5 | Out-Null
        throw "SECURITY FAILURE: unauthenticated access succeeded"
    } catch {
        if ($_.Exception.Message -like "SECURITY FAILURE*") { throw }
        Write-Host "Auth check: unauthenticated request rejected (expected)"
    }

    # No plaintext dev token should exist in a production/dev_mode=false run.
    if (Test-Path (Join-Path $dataDir "secrets\dev_token.txt")) {
        throw "SECURITY FAILURE: dev token was written in a packaged run"
    }

    Write-Host ""
    Write-Host "SIDECAR SMOKE TEST PASSED"
} finally {
    if ($backend -and -not $backend.HasExited) {
        & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    }
    Remove-Item Env:AEGIS_DATA_DIR -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_PORT -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_API_TOKEN -ErrorAction SilentlyContinue
}

# Reproducible foundation validation.
#
# Starts an isolated backend on port 8766 with a temporary data directory,
# exercises the real HTTP API with the real token, and verifies the audit chain.
# This does not touch %LOCALAPPDATA%\AEGIS.

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$dataDir = Join-Path $root "artifacts\foundation-validation"
if (Test-Path $dataDir) { Remove-Item -Recurse -Force $dataDir }

$env:AEGIS_DATA_DIR = $dataDir
$env:AEGIS_PORT = "8766"
$env:AEGIS_DEV_MODE = "true"
$env:AEGIS_ENVIRONMENT = "test"
$env:PYTHONPATH = Join-Path $root "backend"

$python = Join-Path $root ".venv\Scripts\python.exe"
$base = "http://127.0.0.1:8766/api/v1"

Write-Host "Starting isolated backend on $base"
$backend = Start-Process -FilePath $python -ArgumentList "-m", "app" -WorkingDirectory $root -PassThru -WindowStyle Minimized

try {
    $healthy = $false
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $health = Invoke-RestMethod "$base/health" -TimeoutSec 2
            $healthy = $true
            break
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $healthy) { throw "Backend did not start" }

    Write-Host "Health: $($health.status) / mode=$($health.operating_mode) / db=$($health.checks.database) / keyring=$($health.checks.keyring)"

    $token = (Get-Content (Join-Path $dataDir "secrets\dev_token.txt") -Raw).Trim()
    $headers = @{ "X-AEGIS-Token" = $token }

    # Unauthenticated access must fail.
    try {
        Invoke-RestMethod "$base/workspaces" -TimeoutSec 5 | Out-Null
        throw "SECURITY FAILURE: unauthenticated workspace access succeeded"
    } catch {
        if ($_.Exception.Message -like "SECURITY FAILURE*") { throw }
        Write-Host "Auth check: unauthenticated request rejected (expected)"
    }

    $workspace = Invoke-RestMethod -Method Post -Uri "$base/workspaces" `
        -Headers $headers -ContentType "application/json" `
        -Body '{"name":"Foundation Validation","description":"isolated validation run"}'
    Write-Host "Workspace created: $($workspace.id) mode=$($workspace.mode)"

    $listed = Invoke-RestMethod "$base/workspaces" -Headers $headers
    if ($listed.total -lt 1) { throw "Workspace list did not contain the created workspace" }
    Write-Host "Workspace list: $($listed.total) visible"

    $fetch = Invoke-RestMethod "$base/workspaces/$($workspace.id)" -Headers $headers
    if ($fetch.name -ne "Foundation Validation") { throw "Workspace round-trip mismatch" }
    Write-Host "Workspace fetch: OK"

    # Verify the hash-chained audit log using the application's own verifier.
    $verifyScript = @"
from app.config import Settings
from app.core.database import Database
from app.audit_engine.service import verify_chain

settings = Settings()
db = Database(settings.database_path)
session = db.session_factory()
ok, bad = verify_chain(session)
session.close()
print(f"AUDIT_CHAIN ok={ok} first_bad_seq={bad}")
raise SystemExit(0 if ok else 1)
"@
    $verifyScript | & $python -
    if ($LASTEXITCODE -ne 0) { throw "Audit chain verification failed" }

    Write-Host ""
    Write-Host "FOUNDATION VALIDATION PASSED"
} finally {
    if ($backend -and -not $backend.HasExited) {
        # The reloader spawns worker children; /T kills the whole tree.
        & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    }
    Remove-Item Env:AEGIS_DATA_DIR -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_PORT -ErrorAction SilentlyContinue
}

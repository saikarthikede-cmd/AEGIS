# Data rollback: restore a pre-upgrade encrypted backup into a fresh directory and
# verify it boots. Stop AEGIS before running. See docs\ROLLBACK.md for the full
# runbook (application rollback is a separate, non-destructive step).
#
#   powershell -ExecutionPolicy Bypass -File scripts\rollback.ps1 `
#       -Backup D:\aegis-backups\pre-0.1.0.aegisbak -DataDir D:\aegis-rollback
#
# The passphrase is read interactively by aegis-backup (never passed on the command
# line, never logged).

param(
    [Parameter(Mandatory = $true)][string]$Backup,
    [Parameter(Mandatory = $true)][string]$DataDir,
    [int]$Port = 8793
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\common.ps1"
$root = Get-RepoRoot
Set-Location $root

$python = Get-VenvPython -Root $root
$backupPath = (Resolve-Path $Backup).Path
$target = [System.IO.Path]::GetFullPath($DataDir)

if (Test-Path $target) {
    if ((Get-ChildItem -Force $target | Measure-Object).Count -gt 0) {
        throw "Rollback target '$target' is not empty; refusing to overwrite. Choose an empty directory."
    }
} else {
    New-Item -ItemType Directory -Force -Path $target | Out-Null
}

$env:PYTHONPATH = Join-Path $root "backend"
$env:AEGIS_DATA_DIR = $target
$env:AEGIS_PORT = "$Port"
$env:AEGIS_HOST = "127.0.0.1"
$env:AEGIS_DEV_MODE = "false"
$env:AEGIS_EXTERNAL_EGRESS_ENABLED = "false"

try {
    Write-Host "== Restoring backup into $target =="
    & "$root\.venv\Scripts\aegis-backup.exe" restore $backupPath --data-dir $target
    if ($LASTEXITCODE -ne 0) { throw "Restore failed (exit $LASTEXITCODE)" }

    $token = "rollback-verify-token-0123456789abcdef"
    $env:AEGIS_API_TOKEN = $token
    Write-Host "== Booting restored data to verify =="
    $backend = Start-Process -FilePath $python -ArgumentList "-m", "app" `
        -WorkingDirectory $root -PassThru -WindowStyle Minimized
    try {
        $health = Wait-ForBackend -Url "http://127.0.0.1:$Port/api/v1/health"
        if ($health.status -ne "ok") { throw "Restored backend health was '$($health.status)'" }

        $verify = @"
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
        $verify | & $python -
        if ($LASTEXITCODE -ne 0) { throw "Audit chain did not verify after restore" }
        Write-Host ""
        Write-Host "ROLLBACK DATA LEG PASSED: restored to $target and verified"
    } finally {
        if ($backend -and -not $backend.HasExited) { & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null }
    }
} finally {
    foreach ($name in @("PYTHONPATH", "AEGIS_DATA_DIR", "AEGIS_PORT", "AEGIS_HOST",
                        "AEGIS_DEV_MODE", "AEGIS_EXTERNAL_EGRESS_ENABLED", "AEGIS_API_TOKEN")) {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
}

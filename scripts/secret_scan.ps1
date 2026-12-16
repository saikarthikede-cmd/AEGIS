# Full-history secret scan (gitleaks) with a local fallback.
#
# Prefers the gitleaks binary on PATH (or AEGIS_GITLEAKS). If gitleaks is not
# installed, falls back to detect-secrets over the tracked files so the check
# still runs on a fresh machine. Fails on any finding.
#
#   powershell -ExecutionPolicy Bypass -File scripts\secret_scan.ps1

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\common.ps1"
$root = Get-RepoRoot
Set-Location $root

$gitleaks = $env:AEGIS_GITLEAKS
if (-not $gitleaks -and (Get-Command gitleaks -ErrorAction SilentlyContinue)) {
    $gitleaks = (Get-Command gitleaks).Source
}

if ($gitleaks -and (Test-Path $gitleaks)) {
    Write-Host "== gitleaks (full history) =="
    & $gitleaks detect --source . --config .gitleaks.toml --no-banner --redact
    if ($LASTEXITCODE -ne 0) { throw "gitleaks found potential secrets (exit $LASTEXITCODE)" }
    Write-Host "No secrets detected."
    exit 0
}

Write-Host "gitleaks not found; falling back to detect-secrets over tracked files."
$python = Get-VenvPython -Root $root
$scan = @"
import subprocess, sys, json
from detect_secrets import SecretsCollection
from detect_secrets.settings import default_settings

EXCLUDE = ("backend/tests/", "docs/manual-testing/", "frontend/e2e/",
           "frontend/e2e-integration/", "audit/", "scripts/", "loadtest/")
files = [
    f for f in subprocess.check_output(["git", "ls-files"], text=True).splitlines()
    if not f.startswith(EXCLUDE)
]
secrets = SecretsCollection()
with default_settings():
    for filename in files:
        secrets.scan_file(filename)
# Only skip known enum labels and well-formed revision/checksum fields.
import re
from pathlib import Path
patterns = {
    "backend/app/local_intelligence/model_provisioning.py": r'MODEL_REVISION = "[a-f0-9]{40}"',
    "backend/app/privacy_engine/contracts.py": r'(PRIVATE_KEY = "private_key"|API_KEY = "api_key"|PASSWORD_ASSIGNMENT = "password_assignment"|HIGH_ENTROPY_SECRET = "high_entropy_secret")',
    "release/release-manifest.json": r'("sha256": *"[A-Fa-f0-9]{64}"|"commit": *"[a-f0-9]{40}"),?',
}
found = {}
for name, matches in secrets.json().items():
    path = Path(name)
    pattern = patterns.get(path.as_posix())
    lines = path.read_text(encoding="utf-8").splitlines() if pattern else []
    for match in matches:
        if pattern and re.fullmatch(pattern, lines[match["line_number"] - 1].strip()):
            continue
        found.setdefault(name, []).append(match)
print(f"Scanned {len(files)} tracked files; findings: {len(found)}")
if found:
    print(json.dumps(found, indent=1)[:2000])
    sys.exit(1)
"@
$scan | & $python -
if ($LASTEXITCODE -ne 0) { throw "detect-secrets found potential secrets" }
Write-Host "No secrets detected."

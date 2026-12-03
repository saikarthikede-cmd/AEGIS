# Starts the AEGIS backend only (useful for browser-based frontend work).

. "$PSScriptRoot\common.ps1"

$root = Get-RepoRoot
Set-Location $root

$python = Get-VenvPython -Root $root
$env:PYTHONPATH = Join-Path $root "backend"
$env:AEGIS_DEV_MODE = "true"

Write-Host "Starting AEGIS backend on http://127.0.0.1:8765"
& $python -m app

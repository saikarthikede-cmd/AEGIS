# Starts the full AEGIS development stack:
#   1. local FastAPI backend
#   2. Vite dev server (via Tauri beforeDevCommand)
#   3. Tauri desktop shell
#
# The backend token is passed to the webview through VITE_AEGIS_TOKEN. This is
# a development convenience; packaged builds use Tauri IPC provisioning.

. "$PSScriptRoot\common.ps1"

$root = Get-RepoRoot
Set-Location $root

$python = Get-VenvPython -Root $root
$env:PYTHONPATH = Join-Path $root "backend"
$env:AEGIS_DEV_MODE = "true"

Write-Host "Starting AEGIS backend..."
$backend = Start-Process -FilePath $python -ArgumentList "-m", "app" -WorkingDirectory $root -PassThru -WindowStyle Minimized

try {
    $null = Wait-ForBackend
    $tokenPath = Join-Path $env:LOCALAPPDATA "AEGIS\secrets\dev_token.txt"
    if (-not (Test-Path $tokenPath)) {
        throw "Backend did not write a dev token at $tokenPath"
    }
    $env:VITE_AEGIS_TOKEN = (Get-Content $tokenPath -Raw).Trim()

    Write-Host "Starting desktop shell..."
    Push-Location frontend
    try {
        & npm run tauri dev
    } finally {
        Pop-Location
    }
} finally {
    if ($backend -and -not $backend.HasExited) {
        Write-Host "Stopping backend..."
        # The uvicorn reloader spawns worker children; /T kills the tree so
        # port 8765 is released when the dev stack exits.
        & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    }
}

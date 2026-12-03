# AEGIS developer scripts (PowerShell)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return (Split-Path -Parent $PSScriptRoot)
}

function Get-VenvPython {
    param([string]$Root)
    $python = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) {
        throw "Python virtual environment not found. Run scripts\setup.ps1 first."
    }
    return $python
}

function Wait-ForBackend {
    param(
        [string]$Url = "http://127.0.0.1:8765/api/v1/health",
        [int]$Attempts = 40
    )
    for ($i = 0; $i -lt $Attempts; $i++) {
        try {
            $response = Invoke-RestMethod -Uri $Url -TimeoutSec 2
            if ($response.status -in @("ok", "degraded")) { return $response }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    throw "AEGIS backend did not become healthy at $Url"
}

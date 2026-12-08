# Bounded local load test against an isolated AEGIS backend.
#
# Starts the real backend on a dedicated port with a temporary data directory and
# a fixed token (egress disabled), drives it with Locust headless, and fails if
# the error rate or p95 latency crosses the thresholds below. This is a
# regression guard for a single-user desktop app, not an internet-scale SLA.
#
#   powershell -ExecutionPolicy Bypass -File scripts\loadtest.ps1
#
# Requires locust in the venv: .\.venv\Scripts\python.exe -m pip install locust

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

. "$PSScriptRoot\common.ps1"
$root = Get-RepoRoot
Set-Location $root

$port = 8788
$token = "loadtest-token-0123456789abcdef0123456789"
$dataDir = Join-Path $env:LOCALAPPDATA "Temp\opencode\AEGIS-loadtest-data"
$resultDir = Join-Path $root "artifacts\loadtest"
$users = if ($env:AEGIS_LOAD_USERS) { [int]$env:AEGIS_LOAD_USERS } else { 10 }
$runTime = if ($env:AEGIS_LOAD_TIME) { $env:AEGIS_LOAD_TIME } else { "30s" }
$maxFailRatio = if ($env:AEGIS_LOAD_MAX_FAIL) { [double]$env:AEGIS_LOAD_MAX_FAIL } else { 0.01 }
$maxP95ms = if ($env:AEGIS_LOAD_MAX_P95_MS) { [int]$env:AEGIS_LOAD_MAX_P95_MS } else { 1500 }
$script:passed = $false

$python = Get-VenvPython -Root $root
if (-not (Test-Path $resultDir)) { New-Item -ItemType Directory -Force -Path $resultDir | Out-Null }
if (Test-Path $dataDir) { Remove-Item -Recurse -Force $dataDir }

$env:AEGIS_API_TOKEN = $token
$env:AEGIS_DATA_DIR = $dataDir
$env:AEGIS_HOST = "127.0.0.1"
$env:AEGIS_PORT = "$port"
$env:AEGIS_ENVIRONMENT = "development"
$env:AEGIS_DEV_MODE = "false"
$env:AEGIS_EXTERNAL_EGRESS_ENABLED = "false"
$env:AEGIS_LOG_LEVEL = "WARNING"
$env:PYTHONPATH = Join-Path $root "backend"

$backend = Start-Process -FilePath $python -ArgumentList "-m", "app" `
    -WorkingDirectory $root -PassThru -WindowStyle Minimized

try {
    Wait-ForBackend -Url "http://127.0.0.1:$port/api/v1/health" | Out-Null
    Write-Host "Load target healthy on port $port"

    $env:AEGIS_LOAD_TOKEN = $token
    $csvPrefix = Join-Path $resultDir "run"
    & $python -m locust -f loadtest\locustfile.py --headless `
        -u $users -r 2 -t $runTime `
        --host "http://127.0.0.1:$port/api/v1" `
        --csv $csvPrefix --only-summary --exit-code-on-error 1
    $locustExit = $LASTEXITCODE
    if ($locustExit -ne 0) { throw "Locust reported request failures (exit $locustExit)" }

    # Parse the CSV summary and enforce explicit thresholds.
    $statsFile = "${csvPrefix}_stats.csv"
    $rows = Import-Csv $statsFile
    $aggregate = $rows | Where-Object { $_.Name -eq "Aggregated" }
    if (-not $aggregate) { throw "Locust CSV had no Aggregated row" }
    $requests = [int]$aggregate."Request Count"
    $failures = [int]$aggregate."Failure Count"
    $p95 = [int]$aggregate."95%"
    $failRatio = if ($requests -gt 0) { $failures / $requests } else { 1.0 }

    Write-Host ""
    Write-Host ("requests={0} failures={1} fail_ratio={2:P2} p95_ms={3}" -f `
        $requests, $failures, $failRatio, $p95)

    if ($failRatio -gt $maxFailRatio) {
        throw "Load failure ratio $failRatio exceeded $maxFailRatio"
    }
    if ($p95 -gt $maxP95ms) {
        throw "p95 latency ${p95}ms exceeded ${maxP95ms}ms"
    }
    Write-Host "LOAD TEST PASSED"
    $script:passed = $true
} finally {
    if ($backend -and -not $backend.HasExited) {
        & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    }
    Get-Process aegis-backend -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -ErrorAction SilentlyContinue
    foreach ($name in @(
        "AEGIS_API_TOKEN", "AEGIS_DATA_DIR", "AEGIS_HOST", "AEGIS_PORT",
        "AEGIS_ENVIRONMENT", "AEGIS_DEV_MODE", "AEGIS_EXTERNAL_EGRESS_ENABLED",
        "AEGIS_LOG_LEVEL", "AEGIS_LOAD_TOKEN"
    )) {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
    if (Test-Path $dataDir) { Remove-Item -Recurse -Force $dataDir -ErrorAction SilentlyContinue }
}

if (-not $script:passed) { exit 1 }

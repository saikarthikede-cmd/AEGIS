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
# Prove detection (including offline name detection) works with outbound sockets
# blocked. The guard allows loopback so the local API and this client still work.
$env:AEGIS_BLOCK_OUTBOUND_SOCKETS = "true"

# C4: a production build must refuse to serve when either test-only mock is
# enabled. Each check launches the packaged sidecar with one flag at a time on a
# dedicated port and requires that it never becomes healthy (the settings guard
# raises before the server starts). A windowed build may show an error dialog and
# keep the process alive, so the process must be killed after the check.
New-Item -ItemType Directory -Force -Path (Join-Path $root "artifacts") | Out-Null
$refusePort = 8790
foreach ($mockVariable in @("AEGIS_MOCK_PROVIDER", "AEGIS_MOCK_EMBEDDINGS")) {
    Write-Host "Checking that a production build refuses to serve with $mockVariable..."
    [Environment]::SetEnvironmentVariable($mockVariable, "true", "Process")
    [Environment]::SetEnvironmentVariable("AEGIS_PORT", "$refusePort", "Process")
    $refuseOut = Join-Path $root "artifacts\sidecar-refuse-$mockVariable.out"
    $refuseErr = Join-Path $root "artifacts\sidecar-refuse-$mockVariable.err"
    $refused = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput $refuseOut -RedirectStandardError $refuseErr
    $served = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            Invoke-RestMethod "http://127.0.0.1:$refusePort/api/v1/health" -TimeoutSec 1 | Out-Null
            $served = $true
            break
        } catch {
            # Not serving (expected).
        }
    }
    if ($refused -and -not $refused.HasExited) {
        & taskkill /PID $refused.Id /T /F 2>&1 | Out-Null
    }
    [Environment]::SetEnvironmentVariable($mockVariable, $null, "Process")
    [Environment]::SetEnvironmentVariable("AEGIS_PORT", "$port", "Process")
    if ($served) {
        throw "SECURITY FAILURE: packaged backend served with $mockVariable set"
    }
    $stderrText = Get-Content $refuseErr -ErrorAction SilentlyContinue | Out-String
    if ($stderrText -notmatch "test mocks are not permitted") {
        throw "SECURITY FAILURE: packaged backend did not report the mock guard for $mockVariable"
    }
    Write-Host "Refused $mockVariable as expected (no listener; guard reported)"
}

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

    # Offline name detection: upload a made-up document containing a person name,
    # parse it, then scan. The scan must mask the name even with outbound sockets
    # blocked, proving the bundled model loads and runs offline.
    $docBody = "Synthetic review notes. The reviewer was Asha Verma, who approved the change."
    $docPath = Join-Path $env:TEMP "aegis-sidecar-names.txt"
    Set-Content -LiteralPath $docPath -Value $docBody -Encoding UTF8
    try {
        # PowerShell 5.1 has no -Form; build the multipart body manually.
        $boundary = [System.Guid]::NewGuid().ToString()
        $fileBytes = [System.IO.File]::ReadAllBytes($docPath)
        $enc = [System.Text.Encoding]::GetEncoding("iso-8859-1")
        $fileText = $enc.GetString($fileBytes)
        $bodyLines = @(
            "--$boundary",
            'Content-Disposition: form-data; name="file"; filename="aegis-sidecar-names.txt"',
            "Content-Type: text/plain",
            "",
            $fileText,
            "--$boundary--",
            ""
        ) -join "`r`n"
        $uploadHeaders = $headers.Clone()
        $uploadHeaders["Content-Type"] = "multipart/form-data; boundary=$boundary"
        $uploaded = Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents" -Headers $uploadHeaders `
            -Body $bodyLines
        Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents/$($uploaded.id)/parse" `
            -Headers $headers | Out-Null
        $report = Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents/$($uploaded.id)/privacy/scan" `
            -Headers $headers
    } finally {
        Remove-Item -LiteralPath $docPath -ErrorAction SilentlyContinue
    }

    $personFindings = @($report.findings | Where-Object { $_.category -eq "person" })
    if ($personFindings.Count -lt 1) {
        throw "OFFLINE NAME DETECTION FAILED: no person finding in packaged sidecar with sockets blocked"
    }
    $nameSpan = $docBody.Substring($personFindings[0].start, $personFindings[0].end - $personFindings[0].start)
    Write-Host "Offline name detection: found '$nameSpan' (category=person) with sockets blocked"
    if ($nameSpan -ne "Asha Verma") {
        throw "OFFLINE NAME DETECTION FAILED: unexpected person span '$nameSpan'"
    }

    # Prove the bundled *lists* (not just the model) are loaded: a made-up name
    # that the model alone misses but the sourced list catches, and a listed UPI
    # handle with no label nearby. A missing list would drop both.
    $listDocBody = "Synthetic note. Ping Kavya Menon for status. Pay to 9812345678@okaxis today."
    $listDocPath = Join-Path $env:TEMP "aegis-sidecar-lists.txt"
    Set-Content -LiteralPath $listDocPath -Value $listDocBody -Encoding UTF8
    try {
        $boundary2 = [System.Guid]::NewGuid().ToString()
        $fileBytes2 = [System.IO.File]::ReadAllBytes($listDocPath)
        $fileText2 = $enc.GetString($fileBytes2)
        $bodyLines2 = @(
            "--$boundary2",
            'Content-Disposition: form-data; name="file"; filename="aegis-sidecar-lists.txt"',
            "Content-Type: text/plain",
            "",
            $fileText2,
            "--$boundary2--",
            ""
        ) -join "`r`n"
        $uploadHeaders2 = $headers.Clone()
        $uploadHeaders2["Content-Type"] = "multipart/form-data; boundary=$boundary2"
        $uploaded2 = Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents" -Headers $uploadHeaders2 `
            -Body $bodyLines2
        Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents/$($uploaded2.id)/parse" `
            -Headers $headers | Out-Null
        $listReport = Invoke-RestMethod -Method Post `
            -Uri "$base/workspaces/$($workspace.id)/documents/$($uploaded2.id)/privacy/scan" `
            -Headers $headers
    } finally {
        Remove-Item -LiteralPath $listDocPath -ErrorAction SilentlyContinue
    }

    $personFindings = @($listReport.findings | Where-Object { $_.category -eq "person" })
    $listedNameFound = $false
    foreach ($finding in $personFindings) {
        $span = $listDocBody.Substring($finding.start, $finding.end - $finding.start)
        if ($span -eq "Kavya Menon") {
            $listedNameFound = $true
            break
        }
    }
    if (-not $listedNameFound) {
        throw "BUNDLED DATA LIST FAILED: common name signal did not find Kavya Menon"
    }
    Write-Host "Bundled name list: found 'Kavya Menon' (model-alone miss)"

    $upiFindings = @($listReport.findings | Where-Object { $_.category -eq "upi_id" })
    if ($upiFindings.Count -lt 1) {
        throw "BUNDLED DATA LIST FAILED: no UPI finding for a listed handle with no label"
    }
    $upiSpan = $listDocBody.Substring($upiFindings[0].start, $upiFindings[0].end - $upiFindings[0].start)
    Write-Host "Bundled UPI list: found '$upiSpan' (category=upi_id) with no label nearby"

    Write-Host ""
    Write-Host "SIDECAR SMOKE TEST PASSED"
} finally {
    if ($backend -and -not $backend.HasExited) {
        & taskkill /PID $backend.Id /T /F 2>&1 | Out-Null
    }
    Remove-Item Env:AEGIS_DATA_DIR -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_PORT -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_API_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_BLOCK_OUTBOUND_SOCKETS -ErrorAction SilentlyContinue
}

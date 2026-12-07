# Run the TEST1 synthetic manual workflow against a backend already started by dev.ps1.
# Creates a new workspace and leaves it in place for inspection. Never enables egress.
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$fixture = Join-Path $root "docs\manual-testing\test1.txt"
$tokenPath = Join-Path $env:LOCALAPPDATA "AEGIS\secrets\dev_token.txt"
$base = "http://127.0.0.1:8765/api/v1"
if (-not (Test-Path $fixture)) { throw "Test fixture not found: $fixture" }
if (-not (Test-Path $tokenPath)) { throw "Dev token missing. Start scripts\dev.ps1 first." }
$token = (Get-Content $tokenPath -Raw).Trim()
$headers = @{ "X-AEGIS-Token" = $token }

function Invoke-AegisApi {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [ValidateSet("GET", "POST", "PUT", "PATCH", "DELETE")][string]$Method = "GET",
        [object]$Body = $null
    )
    $params = @{ Uri = "$base$Path"; Method = $Method; Headers = $headers; TimeoutSec = 30 }
    if ($null -ne $Body) {
        $params.ContentType = "application/json"
        $params.Body = ConvertTo-Json -InputObject $Body -Depth 20
    }
    try {
        return Invoke-RestMethod @params
    } catch {
        $statusCode = $_.Exception.Response.StatusCode.value__
        $responseBody = ""
        try {
            $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
            $responseBody = $reader.ReadToEnd()
            $reader.Dispose()
        } catch { }
        throw "API $Method $Path failed: HTTP $statusCode $responseBody"
    }
}

Write-Host "[1/7] Checking backend health..."
$health = Invoke-RestMethod "$base/health" -TimeoutSec 5
if ($health.status -ne "ok") { throw "Backend is not healthy: $($health | ConvertTo-Json -Compress)" }
Write-Host "      health=$($health.status); database=$($health.checks.database); keyring=$($health.checks.keyring)"

$suffix = Get-Date -Format "yyyyMMdd-HHmmss"
Write-Host "[2/7] Creating synthetic test workspace..."
$workspace = Invoke-AegisApi -Path "/workspaces" -Method POST -Body @{
    name = "TEST1 Manual $suffix"; mode = "controlled_external"; classification = "internal"
}
Write-Host "      workspace_id=$($workspace.id)"

Write-Host "[3/7] Uploading docs/manual-testing/test1.txt..."
$curl = Get-Command curl.exe -ErrorAction SilentlyContinue
if (-not $curl) { throw "curl.exe not found; Windows 10/11 includes curl.exe." }
$uploadJson = & $curl.Source --silent --show-error --fail `
    -H "X-AEGIS-Token: $token" `
    -F "file=@$fixture;type=text/plain" `
    "$base/workspaces/$($workspace.id)/documents"
if ($LASTEXITCODE -ne 0) { throw "curl.exe upload failed with exit code $LASTEXITCODE" }
$document = $uploadJson | ConvertFrom-Json
Write-Host "      document_id=$($document.id); status=$($document.status); bytes=$($document.size_bytes)"

Write-Host "[4/7] Parsing document..."
$parsed = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/documents/$($document.id)/parse" -Method POST
if ($parsed.status -ne "parsed") { throw "Parse failed: $($parsed | ConvertTo-Json -Compress)" }
Write-Host "      status=$($parsed.status); chunks=$($parsed.chunk_count)"

Write-Host "[5/7] Scanning and sanitizing locally..."
$scan = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/documents/$($document.id)/privacy/scan" -Method POST
Write-Host "      findings=$($scan.finding_count); has_secrets=$($scan.has_secrets)"
Write-Host "      categories=$($scan.by_category | ConvertTo-Json -Compress)"
$sanitized = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/documents/$($document.id)/privacy/sanitize" -Method POST
foreach ($raw in @("ada.example@example.invalid", "AKIAIOSFODNN7EXAMPLE", "FakeOnly-NotASecret-12345")) {
    if ($sanitized.text.Contains($raw)) { throw "Raw test marker remains after sanitization: $raw" }
}
Write-Host "      redacted=$($sanitized.redacted_count); tokenized=$($sanitized.tokenized_count); raw marker check=PASS"

Write-Host "[6/7] Checking local embedding model..."
$model = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/intelligence/model"
if (-not $model.available) {
    Write-Host "      Model is NOT provisioned. Optional one-time step for index/search:" -ForegroundColor Yellow
    Write-Host "      .\.venv\Scripts\aegis-provision-embedding-model.exe --download" -ForegroundColor Yellow
    Write-Host "      Workspace, upload, parse, scan, sanitize all passed. Index/search/preview not run."
    exit 0
}

Write-Host "[7/7] Building index, searching, creating sanitized preview..."
$index = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/intelligence/index" -Method POST
Write-Host "      indexed_chunks=$($index.chunk_count)"
$search = Invoke-AegisApi -Path "/workspaces/$($workspace.id)/intelligence/search" -Method POST -Body @{
    query = "What components process a support request?"; limit = 5
}
Write-Host "      search_hits=$($search.hits.Count)"
$preview = Invoke-AegisApi -Path "/approvals/preview" -Method POST -Body @{
    workspace_id = $workspace.id; query = "What components process a support request?"
    provider = "groq"; agent = "architecture_analysis"; task = "synthetic manual test"
    limit = 5; max_tokens = 512
}
foreach ($raw in @("ada.example@example.invalid", "AKIAIOSFODNN7EXAMPLE", "test1.txt")) {
    if ($preview.payload.Contains($raw)) { throw "Preview leakage check failed: $raw" }
}
Write-Host "      approval_required=$($preview.approval_required); egress_enabled=$($preview.egress_enabled); payload privacy check=PASS"
Write-Host "      payload_hash=$($preview.payload_hash)"
Write-Host "DONE. Workspace left for inspection: $($workspace.id)" -ForegroundColor Green
Write-Host "External egress was not enabled; no provider request was sent."

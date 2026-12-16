# AEGIS Demo Runbook — synthetic walkthrough

A 10–15 minute, fully local demo. Uses only fake data in
`demo/synthetic_vendor_review.txt`. External egress stays off, so nothing is
ever sent to a provider and no API key is needed.

## 0. Before the demo

```powershell
# From the repo root, once:
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1

# Optional, only if you want semantic search during the demo (downloads model
# weights once, then runs offline):
.\.venv\Scripts\aegis-provision-embedding-model.exe --download
```

Then start the app:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
```

A desktop window titled "AEGIS — Context Firewall" opens. The local backend is
at `http://127.0.0.1:8765`. Closing the window stops the backend.

## 1. Suggested workspace

| Field | Value |
|---|---|
| Name | `Northwind Vendor Review` |
| Description | `Synthetic Q1 vendor security review (demo data only)` |
| Mode | `strict_local` |

Create it on the **Workspaces** page.

## 2. The 11 routes and what to show

| Route | What to do / show |
|---|---|
| Dashboard | Landing state, health indicator. |
| Workspaces | Create the workspace above; then rename it and show delete. |
| Documents | Upload `demo/synthetic_vendor_review.txt`, then **Parse** it, then open it to show extracted text and chunks. |
| Intelligence | Show model status. If you provisioned the model: **Build index**, then **Search** for "exposed credentials" and assemble **Context** for one of the section 6 questions. |
| Privacy | **Scan** the document — point out email, phone, private IP and payment data. Credential examples are placeholders in the shared copy. Then **Sanitize** and show identifiers replaced with `[[AEGIS:TOKEN:…]]`. |
| Approval Center | Create an **exact outbound preview** from the sanitized text; show the payload hash and that the page states transmission is disabled. Do **not** enable egress. |
| Agents | Show the agent registry. |
| Task Monitor | Show persisted synchronous execution history (not a live scheduler). |
| Results | Open a stored result to show it is only decrypted after you select it. |
| Audit Center | Show metadata-only events and the tamper-evident hash chain (**Verify**). |
| Settings | Show operating mode and that egress is off. |

## 3. Talk track (privacy boundary)

1. Upload stores the original **encrypted** (AES-256-GCM, per-workspace key).
2. Parsing and indexing happen **locally**; nothing leaves the machine.
3. The privacy scan finds secrets and PII and stores a **metadata-only** report —
   raw values are never returned or logged.
4. Sanitize **irreversibly redacts** secrets and **tokenizes** reversible PII with
   an encrypted, workspace-scoped map.
5. A disclosure preview is bound to the **exact payload bytes** and requires a
   native approval. With egress off (the default), the execute route fails closed.

## 4. Optional: verify without the UI

With the backend running and a dev token present:

```powershell
$token = (Get-Content "$env:LOCALAPPDATA\AEGIS\secrets\dev_token.txt" -Raw).Trim()
$h = @{ Authorization = "Bearer $token" }

# Health (no auth needed)
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health

# Create workspace
$ws = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/v1/workspaces `
  -Headers $h -ContentType "application/json" `
  -Body (@{ name = "Northwind Vendor Review"; description = "demo" } | ConvertTo-Json)

# Upload the synthetic document (multipart)
$form = @{ file = Get-Item .\demo\synthetic_vendor_review.txt }
$doc = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8765/api/v1/workspaces/$($ws.id)/documents" `
  -Headers $h -Form $form

# Parse, then scan for sensitive data
Invoke-RestMethod -Method Post -Headers $h `
  -Uri "http://127.0.0.1:8765/api/v1/workspaces/$($ws.id)/documents/$($doc.id)/parse"
Invoke-RestMethod -Method Post -Headers $h `
  -Uri "http://127.0.0.1:8765/api/v1/workspaces/$($ws.id)/documents/$($doc.id)/privacy/scan"
```

The scan response returns `by_category` counts and metadata-only findings — never
the raw matched values.

## 5. Reset between demos

Delete the workspace on the Workspaces page (this destroys its encrypted blobs
and soft-deletes metadata). To wipe everything, stop the app and remove
`%LOCALAPPDATA%\AEGIS` — this deletes the database, keys, and blobs.

> Note: AEGIS is a prototype, not a certified security product. See
> `docs/KNOWN_LIMITATIONS.md`.

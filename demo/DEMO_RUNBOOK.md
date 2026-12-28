# AEGIS Demo Runbook — synthetic walkthrough

A 10–15 minute, fully local demo. Uses only fake data in
`demo/synthetic_vendor_review.txt`. Sending starts **off**; any user can switch it
on in **Settings** (after a native confirmation). With it off, nothing is sent to a
provider and no API key is needed. The runbook shows the approval path end-to-end,
using a workspace that is *eligible* to send, and shows a Protected workspace being
refused.

> **Test build: use made-up data only.** Detection of names and Indian
> identifiers is not yet good enough for real data (v1.2).

## 0. Before the demo

```powershell
# From the repo root, once:
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1

# Optional, only if you want semantic search during the demo (downloads model
# weights once, then runs offline). A packaged install already bundles them:
.\.venv\Scripts\aegis-provision-embedding-model.exe --download
```

Then start the app:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
```

A desktop window titled "AEGIS — Context Firewall" opens. The local backend is
at `http://127.0.0.1:8765`. Closing the window stops the backend.

## 1. Workspaces to create

Create both of these on the **Workspaces** page. The first is used for the
approval walkthrough; the second demonstrates that Protected content is refused.

| Field | Approval workspace | Protected workspace |
|---|---|---|
| Name | `Northwind Vendor Review` | `Northwind Protected` |
| Description | `Synthetic Q1 vendor security review (demo data only)` | `Protected demo` |
| Mode | `Controlled external` | `Controlled external` |
| Classification | `Internal` | `Protected` |

Why: only a **Controlled external** workspace can be approved for sending, and
**Protected** content is never sent whatever the mode. A `Local only` workspace
is refused too. Changing a workspace to be less restrictive asks for
confirmation first.

## 2. The 12 routes and what to show

| Route | What to do / show |
|---|---|
| Ask | **Start here.** The one-screen flow (v1.2 D8): add a document (drag/drop or pick `demo/synthetic_vendor_review.txt`; it parses and indexes automatically), type a question, choose where it may go ("Stay on this computer" or "Allow AI review of this content" with confirmation), build the masked preview, hide one more item, unmask one non-secret item, approve, send, and read the restored answer. |
| Dashboard | Landing state, health indicator, and the "External sending" status line. |
| Workspaces | Create both workspaces below; show the mode and classification badges, then the **Edit settings** action. |
| Documents | Upload `demo/synthetic_vendor_review.txt` into `Northwind Vendor Review`, then **Parse** it, then open it to show extracted text and chunks. |
| Intelligence | Show model status. If the model is available: **Build index**, then **Search** for "exposed credentials" and assemble **Context** for one of the section 6 questions. |
| Privacy | **Scan** the document — point out email, phone, private IP and payment data. Credential examples are placeholders in the shared copy. Then **Sanitize** and show identifiers replaced with `[[AEGIS:TOKEN:…]]`. |
| Approval Center | Build an **exact outbound preview** for `Northwind Vendor Review` (choose the provider); show the payload (the QUESTION block, then the SOURCES block), the payload hash, and the sending status. Approve it. The **Send** button is only enabled if sending is on (switch it on in Settings). Then switch to `Northwind Protected` and show the preview is refused with a plain-language reason. |
| Agents | Show the agent registry. |
| Task Monitor | Show persisted synchronous execution history (not a live scheduler). |
| Results | Open a stored result to show it is only decrypted after you select it. |
| Audit Center | Show metadata-only events and the tamper-evident hash chain (**Verify**). |
| Settings | Show the sending switch (off by default), the provider list with key/model setup, and the "recognise a key" box. |

## 3. Talk track (privacy boundary)

1. Upload stores the original **encrypted** (AES-256-GCM, per-workspace key).
2. Parsing and indexing happen **locally**; nothing leaves the machine.
3. The privacy scan finds secrets and PII and stores a **metadata-only** report —
   raw values are never returned or logged.
4. Sanitize **irreversibly redacts** secrets and **tokenizes** reversible PII with
   an encrypted, workspace-scoped map.
5. A disclosure preview is bound to the **exact payload bytes** and requires a
   native approval. Sending is off until any user switches it on in Settings
   (native confirmation); otherwise the execute route fails closed.
6. **Protected** content is refused at preview time, with a plain sentence and a
   next step, before any approval exists.
7. Multiple providers are supported (Groq, Gemini, OpenRouter, OpenAI); the key is
   recognised by prefix only and never sent to another provider to identify it.


## 4. Optional: verify without the UI

With the backend running and a dev token present:

```powershell
$token = (Get-Content "$env:LOCALAPPDATA\AEGIS\secrets\dev_token.txt" -Raw).Trim()
$h = @{ Authorization = "Bearer $token" }

# Health (no auth needed)
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health

# Create workspace (Controlled external + Internal, so it is eligible to send)
$ws = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/v1/workspaces `
  -Headers $h -ContentType "application/json" `
  -Body (@{ name = "Northwind Vendor Review"; description = "demo"; mode = "controlled_external"; classification = "internal" } | ConvertTo-Json)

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

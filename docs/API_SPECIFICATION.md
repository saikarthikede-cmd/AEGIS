# API Specification

Base URL: `http://127.0.0.1:8765/api/v1`
Version: `v1`
Content type: `application/json`
Authentication: `X-AEGIS-Token: <token>` (or `Authorization: Bearer <token>`), except `/health`.

Every response carries `X-Request-ID`. Error responses use a single envelope:

```json
{ "error": { "code": "not_found", "message": "Workspace not found" } }
```

Validation errors add `details.errors[]` containing `loc` and `msg` — never the submitted values.

## Implemented endpoints

### GET /health

Unauthenticated. Returns `200` when all checks pass, `503` when degraded.

```json
{
  "status": "ok",
  "service": "AEGIS",
  "version": "1.2.0",
  "commit": "<build commit>",
  "operating_mode": "strict_local",
  "uptime_seconds": 12.345,
  "checks": { "database": "ok", "keyring": "ok" }
}
```

### POST /workspaces

Requires auth. Creates a workspace.

Request:
```json
{ "name": "Payments Review", "description": "PCI scope", "mode": "strict_local" }
```
`name`: 1–120 chars, non-blank after trim. `description`: ≤2000. `mode` optional (`strict_local` | `controlled_external`); defaults to the server's operating mode. Unknown fields → `422`.

Response `201`:
```json
{
  "id": "5b0f...",
  "name": "Payments Review",
  "description": "PCI scope",
  "mode": "strict_local",
  "created_at": "2026-12-03T10:00:00Z",
  "updated_at": "2026-12-03T10:00:00Z"
}
```

Errors: `409 conflict` (active name exists, case-insensitive), `422 validation_error`, `401 unauthenticated`.

### GET /workspaces

Response `200`:
```json
{ "items": [ { "...": "workspace" } ], "total": 1 }
```
Soft-deleted workspaces are excluded.

### GET /workspaces/{workspace_id}

`200` workspace, or `404 not_found`.

### PATCH /workspaces/{workspace_id}

Request (all optional): `{ "name": "...", "description": "...", "mode": "..." }`.
`200` updated workspace; `409` name conflict; `404`; `422`.

### DELETE /workspaces/{workspace_id}

`204` on success. Destroys encrypted blobs, soft-deletes metadata, records an audit event. `404` if not active.

### POST /workspaces/{workspace_id}/documents

Requires auth. Uploads a document as `multipart/form-data` with a `file` part.
The file is validated **before** persistence: the real type is detected from its
bytes (PDF magic, OOXML zip, or UTF-8 text), the client filename is never used to
build a path, and a declared `declared_media_type` form field that disagrees with
the detected type is rejected. The original is stored in the encrypted blob store
under the workspace key.

Optional form fields:
- `declared_media_type`: if present and it disagrees with the detected type → `415 type_mismatch`.
- `allow_duplicate`: `true`/`false` (default `false`). When `false`, uploading content whose
  SHA-256 already exists as an active document in the workspace is rejected with `409 conflict`.
  Set `true` to store an intentional duplicate.

Accepted types: `application/pdf`, DOCX (OOXML), and `text/plain` (also covers
plain-text Markdown).

Response `201`:
```json
{
  "id": "9c1e...",
  "workspace_id": "5b0f...",
  "original_filename": "notes.txt",
  "media_type": "text/plain",
  "size_bytes": 11,
  "sha256": "…64 hex…",
  "status": "uploaded",
  "page_count": null,
  "chunk_count": null,
  "error_code": null,
  "created_at": "2026-12-03T10:00:00Z",
  "updated_at": "2026-12-03T10:00:00Z"
}
```

Errors: `404 not_found` (unknown workspace), `409 conflict` (duplicate content),
`413 payload_too_large`, `415 unsupported_type` / `type_mismatch`,
`422 empty_file`, `401 unauthenticated`.

### GET /workspaces/{workspace_id}/documents

`200` with `{ "items": [...], "total": n }`. Soft-deleted documents are excluded.

### GET /workspaces/{workspace_id}/documents/{document_id}

`200` document, or `404`.

### DELETE /workspaces/{workspace_id}/documents/{document_id}

`204`. Destroys the encrypted original and extracted content immediately and soft-deletes metadata.

### POST /workspaces/{workspace_id}/documents/{document_id}/parse

Requires auth. Parses a stored document locally and writes the extracted text and
provenance to the encrypted blob store. Idempotent for `uploaded`/`failed`
documents; re-parsing a `parsed` document is rejected (`409 invalid_document_state`).

Response `200` with the updated document. On a parse failure the response is still
`200` with `"status": "failed"` and a stable `error_code` (e.g. `invalid_pdf`,
`invalid_docx`, `invalid_text_encoding`, `encrypted_pdf`) — parser internals and
content are never returned.

### GET /workspaces/{workspace_id}/documents/{document_id}/content

Requires auth. Returns the extracted text and provenance for a parsed document.

```json
{
  "format_version": 1,
  "text": "…extracted text…",
  "page_count": 2,
  "provenance": [{ "page": 1, "char_start": 0, "char_end": 512 }]
}
```

Provenance shape depends on the format: TXT uses `line_start`/`line_end`, DOCX uses
`source`/`source_index`, PDF uses `page`; all include `char_start`/`char_end`.

Errors: `409 document_not_parsed` if the document has not been parsed yet.

### GET /workspaces/{workspace_id}/documents/{document_id}/chunks

Requires auth. Returns the structure-aware chunk index for a parsed document.
Chunk text is stored encrypted (never in SQLite); this endpoint serves the
decrypted chunks with provenance.

```json
{
  "document_id": "9c1e...",
  "chunk_count": 7,
  "total": 7,
  "items": [
    {
      "chunk_id": "chunk:9c1e...:0",
      "ordinal": 0,
      "text": "…chunk text…",
      "char_start": 0,
      "char_end": 512,
      "page_start": 1,
      "page_end": 1,
      "heading_path": ["Payments Review"],
      "kind": "content",
      "token_estimate": 128
    }
  ]
}
```

Chunks start at heading boundaries and respect a character budget with overlap.
Token counts are estimates (`chars / 4`), recorded so the context engine can enforce
limits conservatively. For every chunk, `text == extracted_text[char_start:char_end]`.

Errors: `409 document_not_parsed` if the document has not been parsed yet.

### GET /workspaces/{workspace_id}/intelligence/model

Requires auth. Reports whether the local embedding model is provisioned.

```json
{ "available": true, "model_name": "BAAI/bge-small-en-v1.5", "dimension": 384 }
```

`available` is `false` until the operator runs `aegis-provision-embedding-model
--download`. Runtime never downloads the model implicitly.

### POST /workspaces/{workspace_id}/intelligence/index

Requires auth. Builds/refreshes the encrypted workspace vector index from all
parsed documents. Embedding runs locally on CPU.

Response `200`:
```json
{ "workspace_id": "5b0f...", "chunk_count": 128, "generation": "b1c2…" }
```

Errors: `503 embedding_model_unavailable` if the model is not provisioned.

### POST /workspaces/{workspace_id}/intelligence/search

Requires auth. Semantic search over one workspace's index.

Request: `{ "query": "How is data encrypted?", "limit": 10 }` (`limit` 1–100).

Response `200`:
```json
{
  "query": "How is data encrypted?",
  "hits": [
    {
      "workspace_id": "5b0f...",
      "document_id": "9c1e...",
      "chunk_id": "chunk:9c1e...:2",
      "score": 0.708,
      "text": "…chunk text…",
      "char_start": 120,
      "char_end": 340,
      "page_start": 2,
      "page_end": 2,
      "heading_path": ["Storage"],
      "original_filename": "arch.md"
    }
  ]
}
```

`score` is cosine similarity (normalized inner product, higher is better). Errors:
`409 workspace_index_unavailable` if the index is missing or stale (rebuild it),
`503 embedding_model_unavailable`.

### POST /workspaces/{workspace_id}/intelligence/context

Requires auth. Retrieves the top hits and assembles a token-bounded context package
with source references (no external calls).

Request: `{ "query": "...", "limit": 10, "max_tokens": 2048 }`.

Response `200`:
```json
{
  "query": "...",
  "text": "[Source: arch.md (chunk:...:2) — page 2 — Storage]\n…chunk text…",
  "estimated_tokens": 66,
  "source_refs": [ { "document_id": "9c1e...", "chunk_id": "chunk:...:2", "page_start": 2, "filename": "arch.md" } ],
  "included_chunk_ids": ["chunk:...:2"],
  "excluded_chunk_ids": []
}
```

Tokens are counted with the local model tokenizer. Errors: `409
workspace_index_unavailable`, `503 embedding_model_unavailable`.

### POST /workspaces/{workspace_id}/documents/{document_id}/privacy/scan

Requires auth. Scans a parsed document's extracted text locally and stores an
encrypted, **metadata-only** report. No network, no LLM. The response and the
stored report never contain raw matched values.

Response `200`:
```json
{
  "document_id": "9c1e...",
  "finding_count": 3,
  "by_category": { "email": 1, "ipv4_private": 1, "aws_access_key": 1 },
  "findings": [
    { "category": "aws_access_key", "start": 42, "end": 62,
      "detector": "aws_key", "confidence": 0.95, "line": 2 }
  ],
  "has_secrets": true
}
```

Categories include: private keys, API keys, AWS/GitHub/Slack tokens, JWTs, bearer
tokens, connection strings, password assignments, emails, phone numbers, private
IPv4 addresses, credit cards (Luhn-validated), IBANs (mod-97), SSNs, and
high-entropy secrets, Indian identifiers, person names, company words, and
`possible_secret`: a guess for a secret-looking value (6 or more characters mixing
letters with digits or symbols) near a credential word. It is reversible, so the
user can show it for one send; exact secret rules win over it and stay permanent.
Errors: `409 document_not_parsed`.

### GET /workspaces/{workspace_id}/documents/{document_id}/privacy/report

Requires auth. Returns the stored metadata-only report. Errors:
`409 report_not_found` if the document has not been scanned. After
`/privacy/sanitize`, findings include an `action` field (`redacted` | `tokenized`).

### POST /workspaces/{workspace_id}/documents/{document_id}/privacy/sanitize

Requires auth. Detects and sanitizes a parsed document locally. Secrets are
**irreversibly redacted**; reversible PII (emails, phones, private IPs) is replaced
with opaque `[[AEGIS:TOKEN:<hash>]]` tokens. A sanitized derivative is stored
**encrypted** (separate from the original/extracted text), and an encrypted,
workspace-scoped token map is written. Raw values and token mappings are never
returned.

Response `200`:
```json
{
  "document_id": "9c1e...",
  "text": "Contact [[AEGIS:TOKEN:8f3a…]] or key [REDACTED:aws_access_key]",
  "redacted_count": 1,
  "tokenized_count": 1,
  "replacements": [
    { "category": "email", "action": "tokenized", "start": 8, "end": 28,
      "detector": "email", "confidence": 0.6, "line": 1 }
  ]
}
```

Errors: `409 document_not_parsed`.

### GET /workspaces/{workspace_id}/documents/{document_id}/privacy/sanitized

Requires auth. Returns the stored sanitized derivative (never token mappings).
Errors: `409 sanitized_content_not_found` if not yet sanitized.

### GET /audit/events

Requires auth. Returns a page of recorded audit events (newest first), metadata only.
Query: `workspace_id` (optional), `event_type` (optional), `limit` (1–500, default 100),
`offset` (default 0). Each item includes `seq`, `event_type`, `actor`, `workspace_id`,
`payload` (already redacted), `prev_hash` and `entry_hash`.

### GET /audit/verify

Requires auth. Recomputes the hash chain and returns `{ ok, first_bad_seq, event_count }`.
Read-only; it cannot mutate the chain.

### GET /agents

Requires auth. Returns the fixed allowlisted agent registry (name, title, curated
summary and execution mode). Does not expose system prompts or allow the caller to
modify the registry.

### GET /workspaces/{workspace_id}/tasks

Requires auth. Returns paginated task-run metadata for the workspace, newest first.
Task runs are recorded only when an approved execution is attempted; preview creation
alone does not create a run. Fields include status, timestamps, agent/provider, task,
payload hash, optional result id/status and a safe error code. No request or result body
is stored in SQLite.

### GET /workspaces/{workspace_id}/tasks/{task_id}

Requires auth. Returns one task run, scoped to the specified workspace.

### GET /workspaces/{workspace_id}/results

Requires auth. Returns paginated result metadata for the workspace. Result content
remains in encrypted blob storage and is retrieved through the existing
`GET /workspaces/{workspace_id}/results/{result_id}` endpoint.

### GET /workspaces/{workspace_id}/results/{result_id}?restore=true

Requires auth. Returns the stored (tokenized) `text` plus `restored_text`,
`restored_count` and `unresolved_count`. Only tokens that appeared in the approved
payload are restored (from the stored `payload_tokens`); altered, unknown or
not-in-payload tokens are left as they are. An `unsupported` result is never restored
(the masked text is returned with `restored_count` 0). `restored_text` exists only in
this response: it is never written to a log, audit event, task record, database or later
payload.

### GET /policies

Requires auth. Returns the active policy version, allowlisted providers and agents,
and the default decision (`deny`).

### GET /company-terms

Requires auth. Returns the application-scoped company/project word list (applies to
all workspaces): `{ "terms": [...], "total": n, "limit": 5000 }`. The list is stored
encrypted on disk and is never sent anywhere.

### POST /company-terms

Requires auth. Adds one or more terms. Request `{ "terms": ["Acme Corp", "Project Kestrel"] }`.
Terms are trimmed; blanks, over-long terms (> 200 chars) and case-insensitive duplicates
are ignored/rejected; at most 5,000 terms. Returns the updated list. Audit records a
`company_terms.changed` event with counts only, never the values.

### POST /company-terms/import

Requires auth. Imports one term per line from a pasted list: `{ "text": "Acme Corp\nX\n" }`.
Returns the updated list.

### POST /company-terms/remove

Requires auth. Removes terms case-insensitively: `{ "terms": ["acme corp"] }`. Unknown
terms are ignored. Returns the updated list.

### POST /policies/evaluate

Requires auth. **Dry run**: evaluates the deterministic default-deny policy for a
proposed disclosure and returns the decision. Performs no transmission and no
network I/O. Rules: policy version, Strict Local Mode, mode, residual secrets,
sanitization, classification, provider/agent allowlist, task, and approval-hash
binding.

Request:
```json
{
  "workspace_id": "5b0f...",
  "provider": "groq",
  "agent": "security_analysis",
  "task": "review",
  "payload": "sanitized text",
  "approval_hash": "…64 hex…",
  "sanitized": true,
  "residual_secrets": false
}
```

Response `200`:
```json
{
  "decision": "allow",
  "allowed": true,
  "reason": "all_checks_passed",
  "matched_rules": ["R10_allow"],
  "policy_version": "2",
  "classification": "internal",
  "mode": "controlled_external",
  "payload_hash": "…64 hex…"
}
```

Errors: `404 not_found`, `401 unauthenticated`.

### POST /approvals/preview

Requires auth. Runs **local** retrieval + sanitization to build the exact provider
request, then a dry policy pre-check. It does **not** transmit. If policy would
allow (pending approval), a pending approval record is created and the canonical
payload is stored encrypted; the response includes the exact payload, its SHA-256,
source references and a base64 challenge for the desktop shell to sign.

```json
{
  "approval_id": "…",
  "approval_required": true,
  "expires_at": "2026-12-04T10:10:00",
  "provider": "groq",
  "model": "openai/gpt-oss-20b",
  "agent": "architecture_analysis",
  "task": "review",
  "payload_hash": "…64 hex…",
  "payload": "{\"max_completion_tokens\":1024,\"messages\":[…],\"model\":\"…\",\"temperature\":0.0}",
  "source_refs": [{ "document_id": "…", "chunk_id": "…", "filename": "…" }],
  "policy": { "decision": "allow", "reason": "all_checks_passed", "matched_rules": ["R10_allow"], "policy_version": "2" },
  "egress_enabled": false,
  "challenge_b64": "…"
}
```

Outbound payloads use opaque `[Source N]` labels; filenames/page numbers appear only
in `source_refs` (local display). Secrets are `[REDACTED:…]`; reversible PII is
`[[AEGIS:TOKEN:…]]`.

The request may also carry D6 review controls:
- `extra_masks: string[]` (max 50, each 2–200 chars): literal text to hide; each becomes a `USER_MARKED` finding in the question and sources. Any text not found is returned in `unmatched_masks` and is not hidden.
- `unmask: string[]` (max 200 item ids): reversible tokens to leave as raw text for this send only. Secrets have no token and can never be unmasked.

The response adds `items: [{id, category, label, action, count, can_unmask}]` (built
from the merged payload masks, no raw values) and `unmatched_masks: string[]`. Any
change creates a new preview, hash and approval; the earlier pending approval is
rejected through the existing path, with `approval.preview_replaced` and
`privacy.review_changed` (counts only) audit events.

### GET /privacy/name-detection-status

Requires auth. Returns `{ status, message }` where `status` is `loading`, `ready`,
`unavailable` or `disabled`. Safe: no model path or content. Health never waits for the
model; the UI shows "Preparing name detection" while it loads and a plain explanation if
it is unavailable.

### POST /workspaces/{workspace_id}/privacy/reveal

Requires auth. Request `{ "token": "[[AEGIS:TOKEN:…]]" }`. Returns `{ "value": "…" }` for
a reversible token in this workspace's map. Secrets have no token, so they can never be
revealed. Never logged or audited with the value; `409 token_not_revealable` otherwise.

### POST /approvals/desktop-key

Requires auth. Registers the desktop process's ephemeral Ed25519 public key (base64,
32 bytes). One key per backend process; re-registering a different key → `409`.

### POST /approvals/{approval_id}/approve

Requires auth. Accepts `{ "signature_b64": "…" }` produced by the Tauri shell over
the server challenge. The approval is marked `approved` only if the signature
verifies and the challenge is unchanged. Invalid/forged signature → `403`.

### POST /approvals/{approval_id}/reject

Requires auth. Marks a pending approval `rejected`. `204`; `409` if not pending.

### POST /approvals/{approval_id}/execute

Requires auth. Executes an approved preview through the gateway. **Dormant**: with
`AEGIS_EXTERNAL_EGRESS_ENABLED=false` (default) it fails closed with
`503 egress_blocked` before any credential read or network I/O. When enabled and all
controls pass, the exact approved bytes are transmitted once.

### GET /providers · GET /providers/{name} · PUT/DELETE /providers/{name}/credential · PUT /providers/{name}/model

Requires auth. The closed catalog currently includes Groq, Google Gemini, OpenRouter and
OpenAI. Provider status includes (`configured`, `egress_enabled`, `endpoint`, `model`)
and write-only credential management backed by Windows Credential Manager. No endpoint
ever returns a stored credential. Key recognition is prefix-only and does not probe a
provider. Anthropic and xAI are not currently supported.

## Status codes

| Code | Meaning |
|---|---|
| 200 | Success |
| 201 | Created |
| 204 | Deleted / no content |
| 400 | Invalid Host header |
| 401 | Missing/invalid token |
| 404 | Unknown resource |
| 409 | Conflict |
| 413 | Declared body exceeds limit |
| 422 | Validation failure |
| 500 | Internal error (details only in logs) |
| 503 | Security control unavailable |

## Not-yet-implemented endpoints

## Implemented registry/history endpoints

`GET /agents` is implemented and returns the fixed allowlisted agent registry (name, title,
summary and execution mode; never system prompts). `GET /workspaces/{id}/results/{result_id}`
is implemented; `?restore=true` is response-only and restores only tokens from the approved
payload. `GET /audit/events` and `GET /audit/verify` are implemented (read-only, metadata only).

## Non-negotiable contract rules (apply to future endpoints)

- Uploads require authenticated, size-limited, typed requests; parsing failures never leak stack traces.
- Approval responses bind to the exact payload hash.
- `/audit` returns metadata only.
- No endpoint returns key material, token mappings or unredacted provider payloads.

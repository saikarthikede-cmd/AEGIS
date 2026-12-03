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
  "version": "0.1.0",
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

## Planned endpoints (not implemented)

```
POST /documents/upload
GET  /documents/{id}
GET  /documents/{id}/status
GET  /documents/{id}/content
GET  /search
POST /context/prepare
POST /privacy/scan
POST /privacy/sanitize
GET  /privacy/report
GET  /policies
POST /policies/evaluate
GET  /providers
POST /providers/test
GET  /agents
POST /tasks
GET  /tasks/{id}
GET  /approvals
POST /approvals/{id}/approve
POST /approvals/{id}/reject
GET  /results/{task_id}
GET  /audit
```

These will follow the same envelope, auth and validation rules.

## Non-negotiable contract rules (apply to future endpoints)

- Uploads require authenticated, size-limited, typed requests; parsing failures never leak stack traces.
- Approval responses bind to the exact payload hash.
- `/audit` returns metadata only.
- No endpoint returns key material, token mappings or unredacted provider payloads.

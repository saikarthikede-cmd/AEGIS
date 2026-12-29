# Database Design

Engine: SQLite (WAL, `foreign_keys=ON`, **30 s busy timeout**)
ORM: SQLAlchemy 2.1 (typed `Mapped`)
Migrations: Alembic (programmatic upgrade at startup)

**Storage split:** SQLite holds identifiers, status and audit metadata. Document content, chunks, embeddings and token mappings belong in the encrypted blob store. This is deliberate: SQLite file permissions are not encryption.

## Implemented schema (migration `0001_initial`)

### workspaces

| Column | Type | Constraints |
|---|---|---|
| id | VARCHAR(36) | PK, UUID4 string |
| name | VARCHAR(120) | NOT NULL |
| description | TEXT | NULL |
| mode | VARCHAR(32) | NOT NULL, default `strict_local` |
| created_at | DATETIME(tz) | NOT NULL |
| updated_at | DATETIME(tz) | NOT NULL |
| deleted_at | DATETIME(tz) | NULL (soft delete) |

Index: `uq_workspaces_active_name` — `UNIQUE(lower(name)) WHERE deleted_at IS NULL`.

### approvals (migration `0005`, extended `0006`–`0008`)

| Column | Type | Constraints |
|---|---|---|
| id | VARCHAR(36) | PK |
| workspace_id | VARCHAR(36) | indexed |
| workspace_mode | VARCHAR(32) | NOT NULL (bound at approval time) |
| classification | VARCHAR(32) | NOT NULL (bound at approval time) |
| provider / agent / task | VARCHAR | NOT NULL |
| policy_version | VARCHAR(16) | NOT NULL |
| payload_hash | VARCHAR(64) | indexed |
| nonce | VARCHAR(64) | UNIQUE |
| decision | VARCHAR(16) | pending / approved / rejected / revoked |
| proof_hash | VARCHAR(64) | NULL (SHA-256 of the Tauri signature) |
| source_document_ids | TEXT | JSON array (for revocation on delete) |
| created_at / expires_at / consumed_at | DATETIME | |
| detail_json | TEXT | metadata only |

The exact outbound payload is stored **encrypted** in the workspace blob store
(`approval:<id>:payload:v1`) and destroyed when the approval is revoked or its
source documents/workspace are deleted. No matched values or credentials are stored.

### audit_events

| Column | Type | Constraints |
|---|---|---|
| seq | INTEGER | PK autoincrement |
| id | VARCHAR(36) | UNIQUE, NOT NULL |
| occurred_at | DATETIME(tz) | NOT NULL, indexed |
| event_type | VARCHAR(80) | NOT NULL, indexed |
| actor | VARCHAR(80) | NOT NULL, default `local_user` |
| workspace_id | VARCHAR(36) | FK → workspaces(id) ON DELETE SET NULL, indexed |
| payload_json | TEXT | NOT NULL, redacted metadata |
| prev_hash | VARCHAR(64) | NOT NULL |
| entry_hash | VARCHAR(64) | UNIQUE, NOT NULL |

The FK is `SET NULL` so audit history survives workspace metadata changes. Deleted workspace blobs are destroyed before commit.

### documents (migration `0002_documents`)

| Column | Type | Constraints |
|---|---|---|
| id | VARCHAR(36) | PK, UUID4 string |
| workspace_id | VARCHAR(36) | FK → workspaces(id) ON DELETE CASCADE, indexed |
| original_filename | VARCHAR(255) | NOT NULL, sanitised for display only |
| media_type | VARCHAR(128) | NOT NULL, server-detected |
| size_bytes | BIGINT | NOT NULL |
| sha256 | VARCHAR(64) | NOT NULL, indexed |
| status | VARCHAR(32) | NOT NULL, default `uploaded`, indexed |
| page_count | INTEGER | NULL (set by the parser) |
| chunk_count | INTEGER | NULL (set by the chunker) |
| error_code | VARCHAR(64) | NULL |
| created_at / updated_at | DATETIME(tz) | NOT NULL |
| deleted_at | DATETIME(tz) | NULL (soft delete) |

The document's **content is not stored here** — the original bytes live in the
encrypted blob store keyed by `document:<id>:original`. Extracted text/provenance
live at `document:<id>:extracted:v1` and the chunk index (metadata + chunk text) at
`document:<id>:chunks:v1`. Deleting a document destroys all three blobs immediately
and soft-deletes the metadata row.

## Entity map: implemented vs planned

| Logical entity | Status | Storage plan |
|---|---|---|
| Workspace | Implemented | `workspaces` |
| Document | Implemented (P1) | `documents` metadata + encrypted original blob |
| DocumentChunk | Implemented (P1) | metadata + text in encrypted `chunks:v1` blob |
| EmbeddingReference | Implemented (P2) | row map + vectors in encrypted `local-intelligence:index:v1` blob |
| SensitiveFinding | Implemented (P3) | metadata-only spans in encrypted `privacy:<id>:report:v1` blob; no raw secrets |
| SanitizationRecord | Implemented (P3) | metadata-only actions in encrypted `privacy:<id>:report:v1`; sanitized text in `privacy:<id>:sanitized:v1` |
| TokenMapping | Implemented (P3) | encrypted `privacy:tokenmap:v1` blob only; never SQLite plaintext |
| ContextPackage | Implemented (P4) | assembled locally per request; source refs returned; disclosure ledger records hashes/bytes per workspace |
| DisclosureRecord | Implemented (P4/R11) | `disclosure_ledger` (hashes, provider/task, bytes, decision, cumulative bytes); metadata-only audit mirror |
| Policy / PolicyDecision | Implemented (P3) | `policy_engine/` (pure functions); decisions metadata-only |
| Provider | Implemented (P4) | closed registry (no secrets in SQLite); key in Windows Credential Manager |
| Approval | Implemented (P4) | SQLite metadata-only (`approvals`); exact-payload hash binding |
| ProviderRequest | Implemented (P4) | Encrypted preview payload blob + metadata-only audit |
| Agent / Task / AgentExecution | Partial (P4) | two static agents + local orchestrator entry point; no task state machine (P7) |
| AgentResponse | Implemented (P4) | encrypted blob (`broker:*`) + metadata |
| ValidationResult | Implemented (P4) | stored inside the encrypted broker blob |
| AuditEvent | Implemented | `audit_events` |

## Isolation rules

- Every future content table includes `workspace_id` with an indexed FK.
- Queries are always workspace-scoped at the service layer; no "list all chunks" API.
- Token mappings are keyed additionally by workspace and never joined across workspaces.

## Deletion rules

- Workspace delete: destroy blobs → soft-delete row → audit event (one transaction).
- Document delete (P1): destroy original + extracted + chunks + index + privacy report → delete rows → audit.
- There is no hard-delete path for audit events in the prototype.

## Migration policy

- Every schema change ships with an Alembic revision.
- Migrations run automatically at startup inside a transaction.
- Tests exercise the same migration path used in production (no `create_all` shortcut).
- Downgrades exist for reversibility but are not used in normal operation.

## Backup and recovery

`aegis-backup` (Windows-only) provides:
- `export <file.aegisbak>` — passphrase-protected AES-256-GCM archive of the SQLite
  snapshot, encrypted workspace blobs and a backup-key-wrapped master key. Provider
  credentials and model weights are excluded.
- `restore <file.aegisbak> --data-dir <empty dir>` — authenticates the archive, then
  re-wraps the master key with the current user's DPAPI. Refuses a non-empty target.
- `rotate --backup <pre-rotation.aegisbak>` — takes a fresh backup, then re-encrypts
  every blob under a new master key via a crash-safe staged directory swap.

The DPAPI-wrapped master key alone is user/machine-bound; the passphrase-protected
backup is what makes recovery portable. Stop AEGIS before any of these operations.

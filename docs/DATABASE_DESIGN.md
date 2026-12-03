# Database Design

Engine: SQLite (WAL, `foreign_keys=ON`, 5 s busy timeout)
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

## Entity map: implemented vs planned

| Logical entity | Status | Storage plan |
|---|---|---|
| Workspace | Implemented | `workspaces` |
| Document | Planned (P2) | `documents` metadata + encrypted original blob |
| DocumentChunk | Planned (P3) | metadata in SQLite; chunk text in blob store |
| EmbeddingReference | Planned (P3) | metadata; vectors in encrypted index blob |
| SensitiveFinding | Planned (P4) | SQLite (spans/categories only), no raw secrets |
| SanitizationRecord | Planned (P4) | SQLite + encrypted mapping ref |
| TokenMapping | Planned (P4) | encrypted blob only; never SQLite plaintext |
| ContextPackage | Planned (P5) | encrypted blob + metadata row |
| DisclosureRecord | Planned (P5) | SQLite (hashes, source IDs, provider, task) |
| Policy / PolicyDecision | Planned (P5) | SQLite; versioned, append-only decisions |
| Provider | Planned (P6) | SQLite config (no secrets) + DPAPI credential ref |
| Approval | Planned (P6) | SQLite with payload hash binding |
| ProviderRequest | Planned (P6) | SQLite metadata + hashes |
| Agent / Task / AgentExecution | Planned (P7) | SQLite state machine |
| AgentResponse | Planned (P7) | encrypted blob + metadata |
| ValidationResult | Planned (P7) | SQLite |
| AuditEvent | Implemented | `audit_events` |

## Isolation rules

- Every future content table includes `workspace_id` with an indexed FK.
- Queries are always workspace-scoped at the service layer; no "list all chunks" API.
- Token mappings are keyed additionally by workspace and never joined across workspaces.

## Deletion rules

- Workspace delete: destroy blobs → soft-delete row → audit event (one transaction).
- Document delete (P2): destroy original + extracted + chunks + embeddings + derived tokens → delete rows → audit.
- There is no hard-delete path for audit events in the prototype.

## Migration policy

- Every schema change ships with an Alembic revision.
- Migrations run automatically at startup inside a transaction.
- Tests exercise the same migration path used in production (no `create_all` shortcut).
- Downgrades exist for reversibility but are not used in normal operation.

## Backup and recovery

Not yet implemented. Planned: encrypted export of metadata + blobs with an explicit key-export step and documented DPAPI migration caveat (DPAPI blobs are user- and machine-bound).

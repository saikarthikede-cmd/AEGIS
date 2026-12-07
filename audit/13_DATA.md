# Phase L — Data, Migrations and State

## Migrations
Commands run (VERIFIED):
```
python -c "from app.core.database import Database; Database(Settings().database_path).migrate(); print(inspect(...).get_table_names())"
# -> ['alembic_version','approvals','audit_events','documents','workspaces']
alembic downgrade base   # ok
alembic upgrade head     # ok
```
- Fresh upgrade to head works; **downgrade to base and re-upgrade both succeed** (0001→0008).
- Migrations `0001`–`0008` are additive (`batch_alter_table` for SQLite). Backward-compatible shape (add columns/tables); safe for rolling deploy of a local single-process app.
- Each migration has a `downgrade()`. No destructive drop of hot data.
- Long-running lock risk: single-user SQLite; batch alters rebuild the table but tables are tiny. Acceptable.

## Data integrity
- DB-level constraints in `0001`: `UNIQUE(id)`, `UNIQUE(entry_hash)` on audit, unique active workspace name (partial index `WHERE deleted_at IS NULL`), FKs with `ondelete` (`documents.workspace_id` CASCADE, `audit_events.workspace_id` SET NULL). `foreign_keys=ON` pragma.
- Workspace-level invariants enforced in app code + tests.

## Seed/test data
- No seed command exists; no sample data shipped. Test fixtures are synthetic and generated at test time.

## Backups / restore
- **None implemented** (documented in `KNOWN_LIMITATIONS`). RPO/RTO: N/A. For a local
  desktop app the operator backs up `%LOCALAPPDATA%\AEGIS`. **P3 accepted** (documented), but
  notable: no export/restore tool.

## Deletion semantics
- Document delete: destroys original/extracted/chunks/privacy blobs + revokes related approvals (`service.py:339-368`, `test_approval_lifecycle.py`).
- Workspace delete: `destroy()` overwrites+unlinks all blobs, soft-deletes metadata, revokes approvals (`workspace/service.py:129-148`). Secure deletion is best-effort (documented).

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| L1 | P3 | No backup/restore or encrypted export | ACCEPTED (documented) |
- No P0/P1/P2 data/migration finding. Migrations verified round-trip.

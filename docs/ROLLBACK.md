# Rollback runbook (tested)

Scope: recover an AEGIS installation to a known-good state after a bad upgrade or
corruption. Two layers can be rolled back independently:

1. **Application (binaries):** uninstall the candidate, reinstall the previous
   installer. Selectable per MSI/NSIS; does **not** touch `%LOCALAPPDATA%\AEGIS`.
2. **Data (keys + metadata + blobs):** restore a pre-upgrade encrypted backup.

Because the data directory is forward-compatible only within a migration range and
the DPAPI master key is user/machine-bound, **always take a pre-upgrade backup** and
roll data back from it rather than hand-editing the data directory.

## Pre-upgrade step (mandatory)

```powershell
# AEGIS must be stopped first.
.\.venv\Scripts\aegis-backup.exe export D:\aegis-backups\pre-<version>.aegisbak
# Keep the passphrase and the .aegisbak; publish/record the SHA-256 near it.
```

## Verify a backup before relying on it

```powershell
# Restore into a throwaway EMPTY directory and confirm it loads.
.\.venv\Scripts\aegis-backup.exe restore D:\aegis-backups\pre-<version>.aegisbak --data-dir D:\aegis-verify
```

If restore fails its authentication or integrity checks it aborts without writing —
never overwrite the live data directory with an unverified archive.

## Data rollback (automated)

`scripts/rollback.ps1` performs the data leg and verifies the result:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\rollback.ps1 `
    -Backup D:\aegis-backups\pre-<version>.aegisbak -DataDir D:\aegis-rollback
```

It stops nothing implicitly; **stop the app first**. It restores into a fresh empty
`-DataDir` (refusing a non-empty target), boots the backend against it once, checks
`/health`, and reports the workspace/blob counts. Point the app at the restored
directory (or move it into `%LOCALAPPDATA%\AEGIS`) to complete the rollback.

## Application rollback

1. Stop AEGIS.
2. Uninstall the candidate build (Settings → Apps, or the NSIS uninstaller).
3. Install the previous release; verify its `SHA256SUMS.txt` hash first.
4. Launch and confirm `/health` is `ok`.

The uninstaller does not delete `%LOCALAPPDATA%\AEGIS`, so application rollback alone
preserves data; use the data leg above only if the upgrade migrated or corrupted it.

## Verification checklist

- [ ] Pre-upgrade `.aegisbak` exists and its SHA-256 matches the recorded value.
- [ ] Restore into a throwaway directory succeeds (authentication + integrity pass).
- [ ] `scripts/rollback.ps1` reports the expected workspace/blob counts.
- [ ] Restored backend `/health` returns `ok` with `keyring=ok`, `database=ok`.
- [ ] Audit chain verifies: `verify_chain` returns `ok=True`.

Automated coverage: `backend/tests/integration/test_rollback.py` proves the
backup→restore→verify data-rollback path (`aegis-backup` round-trip is also covered in
`backend/tests/unit/test_backup.py`).

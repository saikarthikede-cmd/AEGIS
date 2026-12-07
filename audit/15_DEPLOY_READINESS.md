# Phase N — Build, Config and Deployment Readiness

## Build
- Clean-clone build path is documented (`scripts/setup.ps1`, `scripts/dev.ps1`, `scripts/test.ps1`, `scripts/package.ps1`). 
- Production build: `npm run build` → 0 errors. `cargo build --release` → succeeded (installer built, 63.49 MiB).
- Reproducibility: `npm ci` used in CI; `requirements.lock` pinned; `Cargo.lock` committed.
- Source maps: `vite.config.ts` `sourcemap:false` — not served. OK.
- Backend sidecar: PyInstaller onedir built; model weights excluded (explicit provisioning).

## Config / env
- All `AEGIS_*` vars documented in `.env.example` and read in `config.py`; validated at startup (loopback enforced).
- Packaged launcher forces safe values (`lib.rs:196-205`): `AEGIS_ENVIRONMENT=production`, `AEGIS_DEV_MODE=false`, `AEGIS_HOST=127.0.0.1`, `AEGIS_EXTERNAL_EGRESS_ENABLED=false`.
- No dev/staging values in prod config; credentials never in `.env`.
- Feature flags: none persistent (egress flag defaults off).

## Infra / runtime
- Health/liveness: `GET /health` checks DB + keyring (`health.py`). No separate readiness split (single process). OK.
- Graceful shutdown: lifespan `finally` disposes DB; Tauri kills the child on exit (`lib.rs:296-299`). OK.
- TLS: N/A (loopback). No HTTP→HTTPS redirect needed.
- Container: N/A (desktop). No image to scan.
- Resource limits: none set (desktop process; OS-governed).

## Deploy plan
- Steps: build sidecar → `tauri build` → install NSIS (per-user). Documented in `DEPLOYMENT.md`, `FLOW.md`.
- Rollback: reinstall previous installer; user data in `%LOCALAPPDATA%\AEGIS` is forward-compatible (additive migrations). **No tested rollback of a bad migration.** P3.
- Post-deploy smoke: `scripts/smoke_installer.ps1` runs health + 401 + uninstall in isolation. ✅ (run in this audit — passed).
- Progressive rollout: N/A desktop.

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| N1 | P1 | **All work is uncommitted** (128 entries on `main`); no reviewed/committed release artifact; no tag | **FIX before release** |
| N2 | P3 | Installer not code-signed | BACKLOG / G5 |
| N3 | P3 | No tested rollback for a bad migration | BACKLOG |
- Installed-app smoke **passed** in this audit (isolated per-user dir; health ok; unauth 401; uninstalled).

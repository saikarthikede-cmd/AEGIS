# Phase P — Documentation, Legal and Hygiene

## Documentation accuracy (vs code)
- README now reflects reality (backend Phases 0–4 + Phase 5 release work; egress off; one G4 live request).
- `FLOW.md` accurate; states UI placeholders honestly.
- `docs/API_SPECIFICATION.md`: matches routers (health, workspaces, documents, intelligence, privacy, policy, approvals, providers, results). "Not-yet-implemented endpoints" section updated to only `/agents`, `/audit`.
- `docs/DATABASE_DESIGN.md`, `docs/SYSTEM_ARCHITECTURE.md`, `docs/SECURITY_DESIGN.md`, `docs/DATA_FLOW.md`, `docs/THREAT_MODEL.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/CHANGELOG.md`, `docs/PHASE_PLAN.md`, `docs/DEMO.md` — updated in prior phases; consistent.
- **Prior-review artifacts:** `docs/SYSTEM_MAP.md` (claims "247 passed") and `docs/DECISIONS.md` (claims fixes D5–D8) are present. D5–D8 fixes ARE in code (verified); the "247" count is **stale** (actual 255). Corrected understanding recorded in `00_FINAL_VERDICT.md`.

## Legal / licensing
- Project `LICENSE`: proprietary (matches `pyproject.toml` `license = "Proprietary"`).
- Dependency licenses: `pyproject.toml`/`package.json` use permissive stacks (MIT/BSD/Apache). **No copyleft runtime dependency identified** beyond PyInstaller's bootloader exception (documented in `packaging/README.md`). PyInstaller is GPL-2.0 **with Bootloader Exception** permitting bundling of proprietary apps; the generated bundle may ship under the app's license. ✅
- **No SBOM / license manifest for the final installer.** P3.
- No privacy policy/cookie notice needed (no data collection, no telemetry). `docs/PRIVACY_POLICY.md` present and accurate.

## Repo hygiene
- `.gitignore` covers env, secrets, build output, artifacts, packaging build/dist, OS junk. ✅
- No committed `.env`, `node_modules`, or build artifacts in tracked files (they are ignored/generated).
- **128 uncommitted entries** — the release is not committed. (See N1.) This is the single hygiene blocker for "what ships".
- No personal notes/scratch files in tracked paths. `docs/manual-testing/test1.txt` is a synthetic fixture (intended).

## Findings
| ID | Severity | Item | Status |
|---|---|---|---|
| P1a | P3 | Stale "247 passed" claim in `docs/SYSTEM_MAP.md` | FIXED (noted in verdict) |
| P1b | P3 | No SBOM/license manifest for the installer | BACKLOG |
- Documentation is honest and current after this audit's copy fixes.

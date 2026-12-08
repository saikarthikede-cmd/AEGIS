# AEGIS Architecture Scorecard — current stage (2026-12-08)

Method: provisional 14-dimension 0–5 engineering rubric, evidence-based but **not an
industry-standard or independently calibrated score**. The arithmetic average is a
planning aid, not certification. Baseline: tag `v0.1.0`, rechecked against current HEAD on `release/final-audit`. Owner decisions recorded 2026-12-08: limited pilot; local-only diagnostics; unsigned installer plus published SHA-256; backup/restore, key rotation, disclosure ledger, and isolated parser worker all in scope; certification work excluded from the engineering score. Upload P1 is committed as `b02b7a7`; real-backend E2E/dead-code/docs are committed as `f7de07e`. Installer rebuild/smoke is in progress.

## Verified facts (commands run this session)

| Fact | Evidence |
|---|---|
| Backend tests | **285 passed** (`scripts/test.ps1`/`pytest`, 2026-12-08) |
| Backend coverage | **88%** total; critical modules 94–100% (policy 100, approval-sig 100, audit 98, sanitizer 98, blob 96, detectors 95, tokenmap 95, validation 94, gateway 83, execution 80) |
| Frontend unit | **22 passed**; ESLint + typecheck + build clean |
| E2E | **6** mocked (incl. axe WCAG 2.1+2.2 AA on 11 routes) + **1** real-backend integration |
| Lint/dead-code | ruff clean; vulture(≥80) clean |
| Migrations | 0001–0009 upgrade→base→head round-trip OK |
| Deps | pip-audit 0; npm audit 0 |
| **Not implemented** | cumulative disclosure ledger, rate limiting, isolated parser worker |
| **Not present** | gitleaks/SBOM, CI action SHA-pinning, load test, mutation testing, error tracking, reduced-motion CSS |

## Scores (current state)

| # | Dimension | Score | Evidence |
|---|---|---|---|
| 1 | Data & migrations | **4.5** | encrypted backup/restore + crash-safe key rotation (`1f98e89`, 7 tests); migrations 0001–0009 round-trip |
| 2 | Deploy readiness & rollback | **3.8** | committed on release branch; installer rebuild/smoke underway; unsigned; no tested rollback runbook |
| 3 | Observability & operations | **3.5** | request logs + IDs + audit chain + health; no error tracking/metrics/JSON logs (local-only by design) |
| 4 | Performance (evidence) | **3.0** | host-local benchmark only; no load test; no Core Web Vitals |
| 5 | Accessibility (evidence) | **4.2** | axe 2.1+2.2 AA clean on 11 routes; keyboard dialog focus test; no manual keyboard walkthrough/reduced-motion/target-size check |
| 6 | Test coverage & quality | **4.7** | 278 + 22 + 7; 88%; real backend UI integration; no mutation testing/retrieval benchmark |
| 7 | Intent coverage / completeness | **4.0** | all 11 UI routes + backend workflows; four owner-approved production lifts still absent |
| 8 | Security | **4.0** | auth/host/CORS/crypto/IDOR/injection/fail-closed; no rate limiting; no secret-history scan; actions not SHA-pinned; no SBOM |
| 9 | Code quality / dead-code | **4.7** | ruff+ESLint+vulture clean; dead code removed; duplicate types consolidated |
| 10 | Loops / leaks | **4.5** | no unbounded loops; bounded poll/probe; minor P3 (lock-map growth, some unpaginated lists) |
| 11 | Correctness | **4.7** | fail-closed; no swallowed errors; edge cases + concurrency tested; upload regression fixed and integration-tested |
| 12 | AI / guardrail safety | **4.5** | injection/leak/IDOR tests; no agency; exact-payload binding; response validation |
| 13 | UI functional integrity | **4.7** | all buttons wired; real backend UI upload→parse→scan E2E; states handled; no exhaustive per-element crawler |
| 14 | Docs & hygiene | **4.2** | README/FLOW/CHANGELOG synced; audit evidence exists; SBOM/secret-history scan still absent |

**Current provisional average ≈ (59.0 / 14) = 4.21** after the backup/rotation lift. This is
an engineering planning score only, not a standard or compliance rating. Remaining approved
lifts (perf evidence, deploy runbook, JSON logs/diagnostics, rate limiting/gitleaks/SBOM,
disclosure ledger + isolated parser) are not yet implemented.

## What lifts it to ≥4.4

Need ≈ +0.4 average = **+5.6 total**. All lifts below are **OSS and $0**.

| Dimension | From → To | Change | Free tool |
|---|---|---|---|
| Data & migrations | ✅ 4.5 | encrypted backup/restore + key rotation (`1f98e89`) |
| Performance | 3.0 → 4.0 | Load test + Lighthouse CI budget | Locust (MIT), Lighthouse (Apache) |
| Deploy readiness | 3.5 → 4.5 | Tested rollback runbook; commit/tag; publish SHA-256 (unsigned) | — |
| Observability | 3.5 → 4.5 | Structured JSON logs; local diagnostics bundle; optional self-hosted error tracking | GlitchTip (MIT, self-host) |
| Security | 4.0 → 4.5 | Rate limiting; gitleaks; SHA-pin CI actions; SBOM | slowapi (MIT), gitleaks (MIT), syft/grype (Apache) |
| Intent coverage | 4.0 → 4.5 | Cumulative disclosure ledger (policy rule R11) + isolated parser worker | stdlib multiprocessing (PSF) |

Projected after the remaining approved OSS lifts: 59.0 + ~3.5 ≈ **62.5 / 14 ≈ 4.46**, with
margin to ~4.5 once docs SBOM/license manifest is added. Values are planning estimates, not a
certification.

## Decisions only the owner can make

1. **Release class** — limited pilot (single-user, unsigned) vs public/commercial. Rec: pilot v0.1.
2. **Telemetry stance** — local diagnostics only vs optional self-hosted GlitchTip. Rec: local-only (privacy-first, $0).
3. **Code signing** — (a) unsigned + SHA-256 + documented SmartScreen warning ($0), (b) SignPath free OSS tier (needs public OSS), (c) paid cert. Rec: (a).
4. **Scope of the 4 features** — backup/restore, key rotation, disclosure ledger, isolated parser worker. Rec: all in-scope (cheap, lifts multiple dims).
5. **Certified items out of scope** — SOC 2 / pen test / HSM stay off-score. Confirmed.

## Honest limits
- Without paid signing / a real pen test, Deploy readiness and Security cap near ~4.5, not 5.
- 4.4 is achievable for engineering quality; it is not a compliance rating.

# AEGIS Architecture Scorecard — current stage (2026-12-08)

Method: provisional 14-dimension 0–5 engineering rubric, evidence-based but **not an
industry-standard or independently calibrated score**. The arithmetic average is a
planning aid, not certification. Baseline: tag `v0.1.0`, rechecked against current HEAD on `release/final-audit`. Owner decisions recorded 2026-12-08: limited pilot; local-only diagnostics; unsigned installer plus published SHA-256; backup/restore, key rotation, disclosure ledger, and isolated parser worker all in scope; certification work excluded from the engineering score. Upload P1 is committed as `b02b7a7`; real-backend E2E/dead-code/docs are committed as `f7de07e`. Final installer rebuild and isolated smoke passed 2026-12-08.

## Verified facts (commands run this session)

| Fact | Evidence |
|---|---|
| Backend tests | **303 passed** (2026-12-08, after ledger/parser-worker lifts) |
| Backend coverage | **86.56%** total (gate 85%); critical modules 94–100% (policy 100, approval-sig 100, audit 98, sanitizer 98, blob 96, detectors 95, tokenmap 95, validation 94, gateway 83, execution 80) |
| Frontend unit | **22 passed**; ESLint + typecheck + build clean |
| E2E | **6** mocked (incl. axe WCAG 2.1+2.2 AA on 11 routes) + **1** real-backend integration |
| Lint/dead-code | ruff clean; vulture(≥80) clean |
| Migrations | 0001–0010 upgrade→base→head round-trip OK |
| Deps | pip-audit 0; npm audit 0 |
| **Not implemented** | mutation testing, error tracking/cloud telemetry, reduced-motion CSS, full OS-sandboxed parser worker |
| **Not present** | mutation testing, error tracking, reduced-motion CSS |

## Scores (current state)

| # | Dimension | Score | Evidence |
|---|---|---|---|
| 1 | Data & migrations | **4.5** | encrypted backup/restore + crash-safe key rotation (`1f98e89`, 7 tests); migrations 0001–0010 round-trip; R11 disclosure ledger migration |
| 2 | Deploy readiness & rollback | **4.5** | final installer rebuilt (65.89 MiB) and isolated smoke passed; checksum-published unsigned installer; rollback runbook + restore/boot/audit-chain test |
| 3 | Observability & operations | **4.5** | request IDs; redacted JSON logs; local-only diagnostics CLI/API; no cloud telemetry |
| 4 | Performance (evidence) | **4.0** | Locust bounded load test + Lighthouse CI budgets; one retryable `storage_busy` 503 under burst; p95 within threshold |
| 5 | Accessibility (evidence) | **4.2** | axe 2.1+2.2 AA clean on 11 routes; keyboard dialog focus test; no manual keyboard walkthrough/reduced-motion/target-size check |
| 6 | Test coverage & quality | **4.7** | 303 backend + 22 frontend; 86.56% coverage; real backend UI integration; no mutation testing/retrieval benchmark |
| 7 | Intent coverage / completeness | **4.5** | all 11 UI routes + R11 cumulative disclosure ledger + isolated parser worker (same-user process, timeout; no OS memory sandbox) |
| 8 | Security | **4.5** | auth/host/CORS/crypto/IDOR/injection/fail-closed; rate limiting; clean gitleaks history; SHA-pinned CI actions; CycloneDX SBOMs |
| 9 | Code quality / dead-code | **4.7** | ruff+ESLint+vulture clean; dead code removed; duplicate types consolidated |
| 10 | Loops / leaks | **4.5** | bounded request/worker timeouts and limiter map; minor P3 (some unpaginated lists) |
| 11 | Correctness | **4.7** | fail-closed; upload regression fixed; lock-timeout/ledger/parser edge cases tested; real backend UI integration |
| 12 | AI / guardrail safety | **4.5** | injection/leak/IDOR tests; no agency; exact-payload binding; R11 cumulative byte cap |
| 13 | UI functional integrity | **4.7** | all buttons wired; real backend UI upload→parse→scan E2E; states handled; no exhaustive per-element crawler |
| 14 | Docs & hygiene | **4.5** | README/FLOW/CHANGELOG/rollback/performance/security docs synced; SBOMs + third-party license manifest |

**Current provisional average ≈ 63.0 / 14 = 4.50** after the approved OSS lifts. This is
an engineering planning score only, not a standard or compliance rating. The final installer
was rebuilt and smoke-tested; distribution must include the unsigned installer and committed
checksum, with the SmartScreen warning disclosed.

## Score changes recorded in this pass

| Dimension | Previous → Current | Evidence | Tooling |
|---|---|---|---|
| Data & migrations | 3.0 → 4.5 | Encrypted backup/restore + key rotation (`1f98e89`) | — |
| Performance | 3.0 → 4.0 | Locust local load test + Lighthouse budgets; transient lock maps to retryable 503 | Locust, Lighthouse CI |
| Deploy readiness | 3.8 → 4.5 | SHA-256 manifest + tested data rollback + final installer smoke | — |
| Observability | 3.5 → 4.5 | Redacted JSON logs + local-only diagnostics | — |
| Security | 4.0 → 4.5 | Rate limit; clean gitleaks; SHA-pinned actions; CycloneDX SBOM + license manifest | gitleaks, CycloneDX |
| Intent coverage | 4.0 → 4.5 | R11 cumulative disclosure ledger + spawned parser with hard timeout | stdlib multiprocessing |

The target threshold (**4.4**) is exceeded provisionally at **4.50**. This is still an engineering
planning score, not certification. The final installer rebuild/smoke passed; distribution must
include the unsigned installer and its published SHA-256 checksum.

## Decisions only the owner can make

1. **Release class** — limited pilot (single-user, unsigned) vs public/commercial. Rec: pilot v0.1.
2. **Telemetry stance** — local diagnostics only vs optional self-hosted GlitchTip. Rec: local-only (privacy-first, $0).
3. **Code signing** — (a) unsigned + SHA-256 + documented SmartScreen warning ($0), (b) SignPath free OSS tier (needs public OSS), (c) paid cert. Rec: (a).
4. **Scope of the 4 features** — backup/restore, key rotation, disclosure ledger, isolated parser worker. Rec: all in-scope (cheap, lifts multiple dims).
5. **Certified items out of scope** — SOC 2 / pen test / HSM stay off-score. Confirmed.

## Honest limits
- Without paid signing / a real pen test, Deploy readiness and Security cap near ~4.5, not 5.
- 4.4 is achievable for engineering quality; it is not a compliance rating.

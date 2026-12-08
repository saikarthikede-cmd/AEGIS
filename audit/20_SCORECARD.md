# AEGIS Architecture Scorecard — current stage (2026-12-08)

Method: fixed 14-dimension rubric, each scored 0–5 from evidence I ran in this session.
Baseline: current `main` (8 commits, tag `v0.1.0` + uncommitted fixes). This completes the
re-audit of the six post-tag commits the external reviewer had not finished.

## Verified facts (commands run this session)

| Fact | Evidence |
|---|---|
| Backend tests | **278 passed** (`pytest backend/tests`) |
| Backend coverage | **88%** total; critical modules 94–100% (policy 100, approval-sig 100, audit 98, sanitizer 98, blob 96, detectors 95, tokenmap 95, validation 94, gateway 83, execution 80) |
| Frontend unit | **22 passed**; ESLint + typecheck + build clean |
| E2E | **6** mocked (incl. axe WCAG 2.1+2.2 AA on 11 routes) + **1** real-backend integration |
| Lint/dead-code | ruff clean; vulture(≥80) clean |
| Migrations | 0001–0009 upgrade→base→head round-trip OK |
| Deps | pip-audit 0; npm audit 0 |
| **Not implemented** | backup/restore, key rotation, cumulative disclosure ledger, rate limiting, isolated parser worker |
| **Not present** | gitleaks/SBOM, CI action SHA-pinning, load test, mutation testing, error tracking, reduced-motion CSS |

## Scores (current state)

| # | Dimension | Score | Evidence |
|---|---|---|---|
| 1 | Data & migrations | **3.0** | migrations round-trip; **no** backup/restore; **no** key rotation |
| 2 | Deploy readiness & rollback | **3.5** | installer builds + smoke passes; unsigned; no tested rollback runbook; work uncommitted |
| 3 | Observability & operations | **3.5** | request logs + IDs + audit chain + health; no error tracking/metrics/JSON logs (local-only by design) |
| 4 | Performance (evidence) | **3.0** | host-local benchmark only; no load test; no Core Web Vitals |
| 5 | Accessibility (evidence) | **4.0** | axe 2.1+2.2 AA clean on 11 routes; focus/roles/labels; no keyboard walkthrough, no reduced-motion, no target-size check |
| 6 | Test coverage & quality | **4.5** | 278 + 22 + 7; 88%; critical modules 94–100%; no mutation testing; no retrieval-quality benchmark |
| 7 | Intent coverage / completeness | **4.0** | all 11 UI routes + backend 0–4 done; the 4 "known-limitation" features missing |
| 8 | Security | **4.0** | auth/host/CORS/crypto/IDOR/injection/fail-closed; no rate limiting; no secret-history scan; actions not SHA-pinned; no SBOM |
| 9 | Code quality / dead-code | **4.5** | ruff+ESLint+vulture clean; dead code removed; dup types consolidated; a few ASK items |
| 10 | Loops / leaks | **4.5** | no unbounded loops; bounded poll/probe; minor P3 (lock-map growth, some unpaginated lists) |
| 11 | Correctness | **4.5** | fail-closed; no swallowed errors; edge cases + concurrency tested; migrations round-trip |
| 12 | AI / guardrail safety | **4.5** | injection/leak/IDOR tests; no agency; exact-payload binding; response validation |
| 13 | UI functional integrity | **4.5** | all buttons wired; real-backend integration test added; states handled; no exhaustive per-element crawler |
| 14 | Docs & hygiene | **4.0** | 27 docs; README/FLOW accurate; ADRs; no SBOM/license manifest; no full-history secret scan |

**Current average ≈ (56.0 / 14) = 4.0.** (The external "3.5" predated the 6 commits + this
session's fixes; the UI/E2E/dead-code/upload work lifted several dimensions.)

## What lifts it to ≥4.4

Need ≈ +0.4 average = **+5.6 total**. All lifts below are **OSS and $0**.

| Dimension | From → To | Change | Free tool |
|---|---|---|---|
| Data & migrations | 3.0 → 4.5 | Encrypted workspace backup/export + import CLI; key rotation | existing AES-GCM/HKDF |
| Performance | 3.0 → 4.0 | Load test + Lighthouse CI budget | Locust (MIT), Lighthouse (Apache) |
| Deploy readiness | 3.5 → 4.5 | Tested rollback runbook; commit/tag; publish SHA-256 (unsigned) | — |
| Observability | 3.5 → 4.5 | Structured JSON logs; local diagnostics bundle; optional self-hosted error tracking | GlitchTip (MIT, self-host) |
| Security | 4.0 → 4.5 | Rate limiting; gitleaks; SHA-pin CI actions; SBOM | slowapi (MIT), gitleaks (MIT), syft/grype (Apache) |
| Intent coverage | 4.0 → 4.5 | Cumulative disclosure ledger (policy rule R11) + isolated parser worker | stdlib multiprocessing (PSF) |

Projected: 56.0 + 5.6 = **61.6 / 14 = 4.40** (with margin to 4.5 once docs SBOM is added).

## Decisions only the owner can make

1. **Release class** — limited pilot (single-user, unsigned) vs public/commercial. Rec: pilot v0.1.
2. **Telemetry stance** — local diagnostics only vs optional self-hosted GlitchTip. Rec: local-only (privacy-first, $0).
3. **Code signing** — (a) unsigned + SHA-256 + documented SmartScreen warning ($0), (b) SignPath free OSS tier (needs public OSS), (c) paid cert. Rec: (a).
4. **Scope of the 4 features** — backup/restore, key rotation, disclosure ledger, isolated parser worker. Rec: all in-scope (cheap, lifts multiple dims).
5. **Certified items out of scope** — SOC 2 / pen test / HSM stay off-score. Confirmed.

## Honest limits
- Without paid signing / a real pen test, Deploy readiness and Security cap near ~4.5, not 5.
- 4.4 is achievable for engineering quality; it is not a compliance rating.

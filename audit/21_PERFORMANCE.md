# 21 — Performance & concurrency evidence (2026-12-08)

Method: local, reproducible measurements run on this developer machine against the
real (non-mocked) backend and the real production frontend build. These are
engineering regression guards for a single-user, loopback desktop app, **not**
internet-scale SLAs and not a marketing claim.

## 1. Load test (Locust, MIT)

`scripts/loadtest.ps1` boots the real backend on an isolated port with a temporary
data directory and egress disabled, drives it headless with Locust, then fails on an
error-rate or p95 threshold.

```
profile:     10 concurrent users, spawn 2/s, 30s
workload:    create workspace / upload / list / read / parse / health
result:      failures=0, fail_ratio=0.00%, p95≈49–110 ms (run-to-run)
thresholds:  fail_ratio ≤ 1%, p95 ≤ 1500 ms
verdict:     PASSED
```

## 2. Real defect found and fixed by the load test

The first load run returned **HTTP 500 `sqlite3.OperationalError: database is locked`**
under sustained concurrent writes, and 503s on `/health`, despite the documented
`BEGIN IMMEDIATE` + busy-handler design. Root cause: the SQLite `busy_timeout` (10 s)
was exhausted by queued writers, and the resulting `OperationalError` surfaced as a
generic 500.

Fix (`backend/app/core/database.py`, `backend/app/core/exceptions.py`):
- Raise `busy_timeout` to **30 s** so the single-writer queue serializes without
  surfacing a spurious lock error.
- Map a genuine lock timeout to a **retryable 503 `storage_busy`** with a stable code,
  never a 500 or a leaked traceback. Two regression tests added
  (`backend/tests/integration/test_storage_busy.py`).

After the fix: 0 failures; the backend degrades by waiting, not by erroring.

## 3. Frontend performance & a11y budgets (Lighthouse CI, Apache-2.0)

`frontend/lighthouserc.json` asserts budgets against the production `dist/` build
(desktop preset). Run with `npm run lighthouse`.

| Category | Score | Assertion |
|---|---|---|
| Performance | **100** | warn < 0.8 |
| Accessibility | **100** | error < 0.9 |
| Best practices | **96** | warn < 0.8 |

| Metric | Value | Budget |
|---|---|---|
| First Contentful Paint | ~418 ms | ≤ 2500 ms |
| Largest Contentful Paint | ~612 ms | ≤ 3000 ms |
| Cumulative Layout Shift | 0.025 | **≤ 0.1 (error)** |
| Total Blocking Time | 0 ms | ≤ 300 ms |

## 4. Honest limits
- Numbers are single-machine and vary with host load and disk speed.
- The embedding model is not provisioned here, so real FastEmbed inference cost is
  out of scope; `scripts/benchmark.py` reports model availability separately.
- Locust's generated traffic is far above real single-user usage; it exists to prove
  the app stays correct under concurrency, not to size capacity.

# AEGIS v1.2 completion review (D1–D9)

Line-by-line review of `AEGIS v1.2 Build Prompt.md` (the specification for D1–D9)
against the code and tests on `release/v1.2`. Every row names the file and the test
that proves it. Rows that need a person are marked "person" and stay open.

Legend: **Done** = implemented and proven by an automated test; **Person** = needs a
human (clean-PC test, native dialog); **N/A** = not in v1.2 by design.

## D1 — Detection test set and scorer

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D1.1 | Samples moved to `backend/tests/detection/data/` with `company_terms` | Done | `backend/tests/detection/data/detection_samples.json` | `test_detection_targets.py` |
| D1.2 | Scorer ported, registers company terms, "all alnum hidden" rule | Done | `backend/tests/detection/score_detection.py` | same |
| D1.3 | ≥100 more samples + ≥50 clean; tables/code/config/split values | Done | samples file (383 rows) | `test_detection_targets.py`, `test_detection_formats.py` |
| D1.4 | pytest fails below the D9 targets | Done | `test_detection_targets.py` | itself |
| D1.5 | Rules written from formats, not sentences | Done | `backend/app/privacy_engine/detectors.py` | `test_detection_formats.py` |

## D2 — Categories and overlap handling

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D2.1 | New categories added to SECRET/REVERSIBLE sets | Done | `privacy_engine/contracts.py` | `test_privacy_detectors.py::test_secret_categories_are_flagged_as_secrets` |
| D2.2 | Overlapping findings merged, strongest category wins | Done | `privacy_engine/sanitizer.py::_merge_overlaps` | `test_sanitizer.py` |
| D2.3 | IP-in-connection-string, name/UPI, secret/name-tail cases | Done | sanitizer | `test_sanitizer.py` |
| D2.4 | Property test: sanitize every secret category, re-detect clean | Done | sanitizer | `test_privacy_detectors.py::test_sanitized_secret_is_not_re_detected` |

## D3 — Own rules in `detectors.py`

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D3.1 | Aadhaar (Verhoeff + labelled fallback) | Done | `detectors.py` | `test_privacy_detectors.py::test_aadhaar_requires_verhoeff_or_label` |
| D3.2 | PAN (shape + fourth letter + labelled, case-insensitive) | Done | `detectors.py` | `test_privacy_detectors.py::test_pan_requires_shape_and_fourth_letter`, `test_detection_formats.py::test_pan_lower_or_mixed_case_near_label` |
| D3.3 | GSTIN (state 01–38 + base-36 check) | Done | `detectors.py` | `test_gstin_requires_checksum`, `test_gstin_state_code_must_be_01_to_38` |
| D3.4 | UPI (known handle list; labelled otherwise; not email) | Done | `detectors.py`, `data/upi_handles.txt` | `test_upi_needs_known_handle_or_label` |
| D3.5 | IFSC | Done | `detectors.py` | `test_ifsc_shape` |
| D3.6 | Bank account (9–18 digits near keyword; grouped) | Done | `detectors.py` | `test_bank_account_needs_keyword_context`, `test_bank_account_grouped_with_spaces_or_dashes` |
| D3.7 | Indian mobile (+91/91/0, separators, labelled bare) | Done | `detectors.py` | `test_indian_mobile_prefix_and_bare`, `test_indian_mobile_with_bracketed_country_code` |
| D3.8 | Cards (Amex/RuPay/Discover/Diners, Luhn) | Done | `detectors.py` | `test_amex_and_issuer_cards`, `test_card_issuer_and_luhn_near_misses` |
| D3.9 | Public IPv4 (valid, not private/loopback/version) | Done | `detectors.py` | `test_public_ipv4_excludes_private_and_version` |
| D3.10 | Password identifiers (whole id, weak/strong words, refs/placeholders) | Done | `detectors.py` | `test_password_setting_matches_whole_identifier`, `test_password_setting_ignores_placeholders_and_refs`, `test_detection_formats.py` |
| D3.11 | Password in prose (is/was/imperative/qualified) | Done | `detectors.py` | `test_password_in_prose`, `test_password_in_imperative_prose` |
| D3.12 | New v1.2 formats (PGPASSWORD, `=>`, XML/HTML, CLI, headers, SQL) | Done | `detectors.py` | `test_detection_formats.py` |

## D4 — Person names with Presidio

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D4.0 | Spike: Presidio + spaCy import on Python 3.13 | Done | pyproject pins | imports in `test_names.py` |
| D4.1a | `names.py::detect_names` PERSON only | Done | `privacy_engine/names.py` | `test_names.py::test_detect_names_finds_person` |
| D4.1b | Registry contains only the spaCy recognizer (no tldextract) | Done | `names.py` | `test_detect_names_uses_only_person_recognizer` |
| D4.1c | Model loaded from a bundled dir, hash-verified | Done | `name_model.py` | `test_names.py::test_snapshot_verifies_after_provisioning` |
| D4.1d | Fail closed when enabled and model missing/tampered | Done | `detectors.py`, `names.py` | `test_detect_names_fails_closed_when_model_missing`, `test_name_detection_failclosed.py` |
| D4.1e | Lazy load + background warm; health never waits | Done | `core/lifecycle.py` | `test_name_status_is_loading_then_ready` |
| D4.1f | 100k-char windows with overlap | Done | `names.py` | `test_long_text_is_scanned_in_windows` |
| D4.1g | md vs sm comparison recorded; owner chose md | Done | `docs/NAME_LIST_SOURCE.md`, `docs/DECISIONS.md` | documentation |
| D4.1h | Indian-name list second signal; recall with/without | Done | `names.py`, `data/indian_names.txt` | `test_indian_name_lexicon.py`, `test_common_name_list_is_the_second_signal` |
| D4.1i | Packaged sidecar proven offline with sockets blocked | Done | `scripts/smoke_sidecar.ps1` | smoke test |
| D4.1j | Licence notices include the model/libs | Done | `release/THIRD_PARTY_LICENSES.md` | `scripts/generate_license_manifest.py` |
| D4.2 | "Preparing name detection" status shown while loading | Done | `api/routes/privacy.py`, `components/NameDetectionBanner.tsx` | `test_privacy_api.py::test_name_detection_status_is_safe_and_authenticated` |

## D5 — Company word list

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D5.1 | Routes list/add/import/remove with limits | Done | `api/routes/company_terms.py` | `test_company_terms_api.py` |
| D5.2 | Encrypted purpose-bound storage; backup/rotation | Done | `company_terms_service.py`, `backup.py` | `test_backup.py`, `test_company_terms_api.py` |
| D5.3 | Matching linear with 5,000 terms on 100 KB | Done | `company_terms.py` | `test_matching_is_fast_with_5000_terms` |
| D5.4 | UI Company words section | Done | `pages/SettingsPage.tsx` | `app.spec.ts` (settings) |
| D5.5 | Audit counts only, no values | Done | `company_terms.py` route | `test_audit_event_carries_counts_not_values` |

## D6 — Review before sending

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D6.1 | Readable system/user messages + collapsed exact bytes | Done | `components/ReviewPanel.tsx` | `AskPage.test.tsx`, `ApprovalPage.test.tsx` |
| D6.2 | Highlights with category labels, no raw values | Done | `lib/highlightReview.tsx` | `ApprovalPage.test.tsx` |
| D6.3 | "Also hide this" + "Always hide this" | Done | `hooks/useReviewSession.ts` | `ApprovalPage.test.tsx` (A1/A2), `AskPage.test.tsx` |
| D6.4 | "Show it" per send; secrets have no control | Done | `ReviewPanel.tsx` | `ApprovalPage.test.tsx` |
| D6.5 | "Check what this was" via reveal route | Done | `api/routes/privacy.py` | `test_name_detection_failclosed.py` |
| D6.6 | `extra_masks` (≤50, 2–200) and `unmask` (≤200) | Done | `preview_service.py`, `schemas.py` | `test_approval_api.py` |
| D6.7 | `items` built without raw values | Done | `preview_service.py::_review_items` | `test_preview_review.py` |
| D6.8 | New preview + new approval; old rejected; counts-only events | Done | `preview_service.py` | `test_unmask_changes_exact_payload_and_rejects_previous_pending` |
| D6.9 | Hidden items persist across every review action (A1) | Done | `hooks/useReviewSession.ts` | `AskPage.test.tsx`, `useReviewSession.test.ts`, integration E2E |
| D6.10 | Unmatched hide reported; newest preview shown (A2) | Done | `preview_service.py`, hook | `test_unmatched_extra_mask_is_reported_without_masking`, `AskPage.test.tsx` |

## D7 — Real values in answers

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D7.1 | Validation treats only secret categories as leaks | Done | `response_validation.py` | `test_prompt_injection.py::test_validate_response_person_and_date_remain_suggested` |
| D7.2 | Store `payload_tokens` with the result | Done | `execution.py`, `result_broker.py` | `test_task_history_api.py` |
| D7.3 | `?restore=true` restores only payload tokens | Done | `api/routes/results.py` | `test_result_restore_only_payload_tokens_and_unsupported_stays_masked` |
| D7.4 | Altered/unknown tokens stay as-is; other workspace refused | Done | `results.py` | `test_result_restore_leaves_altered_and_unknown_tokens_as_is` |
| D7.5 | Unsupported answers never restored | Done | `results.py` | same test |
| D7.6 | Restored text never logged/audited/persisted | Done | `results.py` | `test_task_history_api.py`, `verify_no_raw_values.py` |
| D7.7 | ResultsPage shows restored text + masked switch + copy | Done | `pages/ResultsPage.tsx`, `ReviewPanel.tsx` | `app.spec.ts` |

## D8 — One screen

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D8.1 | "Ask" is the first navigation item | Done | `app/navigation.ts` | `app.spec.ts` (all routes) |
| D8.2 | Add document (drag/drop, parse + index automatically) | Done | `pages/AskPage.tsx` | `AskPage.test.tsx`, integration E2E |
| D8.3 | Ask box + reviewer choice | Done | `AskPage.tsx` | `AskPage.test.tsx` |
| D8.4 | Destination choices, restrictive default, confirmation | Done | `AskPage.tsx` | `AskPage.test.tsx` |
| D8.5 | Review (D6) | Done | `ReviewPanel.tsx` | `AskPage.test.tsx` |
| D8.6 | Approve (native) + send progress | Done | `AskPage.tsx` | mocked E2E; native box is a **person** step |
| D8.7 | Answer (D7) + audit link | Done | `ReviewPanel.tsx` | `AskPage.test.tsx` |
| D8.8 | Keyboard works; axe passes; Playwright mocked + integration | Done | `e2e/`, `e2e-integration/` | `app.spec.ts`, `app.integration.spec.ts` |

## D9 — Targets, documents and release

| # | Requirement | Status | File | Test |
|---|---|---|---|---|
| D9.1 | Targets met and guarded by pytest | Done | `test_detection_targets.py` | itself (see score below) |
| D9.2 | Performance reported (cold load, warm 100 KB, installer, memory) | Done | `docs/IMPLEMENTATION_STATUS.md` | measured (see report) |
| D9.3 | KNOWN_LIMITATIONS updated and consistent | Done | `docs/KNOWN_LIMITATIONS.md` | this review |
| D9.4 | README/CHANGELOG/IMPLEMENTATION_STATUS/DECISIONS/DEMO updated | Done | those files | this review |
| D9.5 | Alembic migration only if needed | Done | v1.2 added `0010_disclosure_ledger` and `0011_app_settings` (needed for R11 and user settings) | migration tests |
| D9.6 | Clean-PC test on a real machine | **Person** | `demo/CLEAN_PC_TEST.md` | not yet run by a person |

## Release checklist

| Item | Status | Evidence |
|---|---|---|
| `scripts/test.ps1` passes | Done | exit 0 (see report) |
| Detection targets pass and are guarded | Done | `test_detection_targets.py` |
| No outbound network during detection | Done | `test_detect_names_makes_no_network_calls`, `smoke_sidecar.ps1` |
| `scripts/package.ps1` builds the installer | Done | see report |
| Clean-PC install/open/ask/hide/unmask/approve/send/read/audit | **Person** | `demo/CLEAN_PC_TEST.md` |
| Protected and Local-only refused | Done | `test_refusal_controls.py` |
| No raw value in logs/SQLite/audit | Done | `scripts/verify_no_raw_values.py`, `test_no_raw_values.py` |
| Tag `v1.2` | **Person** | owner tags after the clean-PC test; this run tags `v1.2.0-rc1` |

## Final Completion Prompt parts A–G

| Item | Status | Evidence |
|---|---|---|
| A1 hidden items persist; shared hook; limit; clear-with-notice | Done | `hooks/useReviewSession.ts`, `components/ReviewPanel.tsx`; `AskPage.test.tsx`, `ApprovalPage.test.tsx`, `useReviewSession.test.ts`, `app.integration.spec.ts` |
| A1 real-backend hide-two/unmask-one/no-leak test | Done | `e2e-integration/app.integration.spec.ts` ("hidden items never reach the provider") |
| A2 newest preview shown; stage reset; always-hide order; no stale response | Done | hook + tests |
| A3 Ask page offers every review action incl. always-hide and answer copy | Done | `components/ReviewPanel.tsx`; `AskPage.test.tsx` |
| B1 new secret/ID formats | Done | `detectors.py`; `test_detection_formats.py` |
| B2 ≥60 secret/ID + ≥40 clean; every kind ≥8 | Done | `detection_samples.json`; `test_detection_targets.py` |
| B3 data files SHA-256 verified, fail closed; packaging fails; smoke proves lists | Done | `data_integrity.py`, `aegis_backend.spec`, `build_backend.ps1`, `smoke_sidecar.ps1`; `test_data_integrity.py` |
| B4 "Preparing name detection" status | Done | `api/routes/privacy.py`, `NameDetectionBanner.tsx`; `test_privacy_api.py` |
| C1 leak scan covers v1.2 features + second question | Done | `scripts/verify_no_raw_values.py` |
| C2 name detection on (script fails if model absent) | Done | same |
| C3 restore/reveal tests | Done | `test_task_history_api.py`, `test_name_detection_failclosed.py` |
| C4 test-only code refused in the packaged app; lib.rs clears env | Done | `smoke_sidecar.ps1`, `lib.rs` |
| D-1 completion table | Done | this file |
| D-2 v1.1 regression tests | Done | `test_v11_regression.py` |
| D-3 documents match code | Done | docs updated (this run) |
| D-4 clean-PC checklist | Done | `demo/CLEAN_PC_TEST.md` |
| E1 `scripts/test.ps1` exit 0 | Done | 597 backend tests, 88.38% coverage, 80 frontend, 12 browser E2E, 4 integration; exit 0 (2026-12-30 at `2e5c0c6`) |
| E2 `verify_no_raw_values.py` passes | Done | self-test + flow exit 0 |
| E3 backend suite three times | Done | three runs exit 0 |
| E4 Pillow check | Done | 13.0.0 still latest; exception stays |
| E5 Docker build/health/401/egress-off | Done | compose up healthy; checks passed |
| E6–E9 installer build + smoke + manifest | Done | 183.17 MiB (192,068,370 bytes), SHA-256 `C8148E0896550C7B8D5BA7252BF88A92BDF403BDDE5AD20A8189FA6CD2181E9D`, built from `0d57c8a`; installer/sidecar smoke + desktop install/launch/screenshot/uninstall passed |
| E10 push + CI green | In progress | release push and final CI run pending |
| F merge + tag `v1.2.0-rc1` | In progress | pending E10 green |


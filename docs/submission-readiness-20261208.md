# Submission readiness checks — December 8, 2026

## Scope and version

Baseline: `286da1b` on `feature/v1`, application behavior from `113dd5e`. The working tree changes during this check were documentation, the blank USDA configuration example, and evidence scripts; no application behavior was changed. No external model or USDA API calls were made. No hosted state was modified and no Render deployment was triggered.

## Fresh Docker validation

Built `pantry-pilot-submission:20261208` with `docker build --no-cache`. The pinned base and all requirements installed successfully. Image ID: `sha256:2ec8be9a918ac1c1586dbdf6ead687be058237859825225ce8c4e8b4848f4ecb`. Manifest-list digest: `sha256:f094cca3e0d426bf3f05a962f509942ef1641bb65566436b079f179394da5f2e`.

A new disposable Linux container used an empty writable state directory, `SEED_DEMO=1`, no API keys, and no host state mount. Its health check reported healthy. It ran as UID 1000, not root. The following **16 checks passed** in `artifacts/container_submission_smoke.py`:

1. No `.env`, model key, USDA key, passcode or test directory in the container.
2. Non-root application user.
3–10. HTTP 200 from `/health`, `/mobile`, `/`, `/docs`, `/openapi.json`, `/api/catalog`, `/api/profile` and `/api/pantry`.
11. `/api/model-status` correctly reports the model as unconfigured.
12. `/api/proposals` returns a qualified, 21-meal `verified_fallback` without credentials.
13. Targets remain training 2300–2900 kcal / at least 110 g protein and rest 2000–2600 kcal / at least 100 g protein.
14. Explicit approval persists the same meals, verified with a new week-read request.
15. Inventory can be set to three eggs and read back.
16. Reusing the old pantry version returns HTTP 409.

One generation took **2.803 seconds** end to end inside the local container: reported search time 2.765 seconds and model time 0.0 seconds. This is one no-model local run, not hosted latency or an inference benchmark.

A separate request from the Windows host to `http://127.0.0.1:18097/health` returned `{"status":"ok","recipes":64,"version":"0.1.0"}`. The container port was bound to loopback only. This confirms the host-to-container API route, in addition to the internal HTTP checks. It does not demonstrate portability to every instructor machine.

## First attempt and environment limits

Before the container check, an isolated production-file copy launched through the existing Windows Python environment exceeded its startup deadline. It was stopped, and its result remains in `artifacts/submission-readiness-native-20261208.json`. No successful native startup is claimed. Docker Desktop initially was not running; sandbox access to its pipe and to the mapped local port was blocked. Authorized host access resolved those access restrictions. These observations are retained separately from application failures.

## Data consistency verification

`python -m data_import.verify_library` completed successfully:

- 635 source-file hashes verified; SQLite integrity `ok` and SQLite/JSONL payloads matched.
- 613 imported records, one quarantined template and 612 retrievable candidates.
- 64 production records, 53 quantity-complete records and 49 standalone planning options; 184 ingredient records from a fresh runtime load.
- The ten earlier curated yield and macro-label transcriptions matched retained records.

This verifies saved-source and transcription consistency, not scientific nutrition accuracy. The different record counts represent different admission stages and must not be interchanged.

## Submission documentation corrections

README and QUICKSTART now point to `feature/v1`, describe search-first planning and the two shared workspaces, use current catalog counts, and distinguish photo smoke evidence from an accuracy benchmark. `.env.example` now includes an empty `FDC_API_KEY` entry. No secret was inserted. The repository's free text default and the hosted FlashX configuration remain clearly distinguished.

## Remaining work

The report draft documents pending human meal ratings, diverse photo annotations and matched nutrition references. Do not fill those templates with invented results. The final team review, presentation and recording remain to be completed. The new checks are appended to the combined evaluation record; earlier failure rows remain unchanged.

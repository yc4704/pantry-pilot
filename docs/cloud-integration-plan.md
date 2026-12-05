# English display and shared cloud demo

Scope approved in chat on 2026-12-04: preserve the teammate's complete mobile frontend and backend changes, correct Chinese recipe display, and prepare the same app for team use through a hosted URL. Render is the selected implementation default; provider keys remain server-side. No paid resources, account system, or nutrition-target changes.

## Branch audit

Fetch all remote refs and inspect their complete Git trees and unique changes. Record exact commits and containment in `artifacts/branch-audit-20261204.json`. Base integration on the latest mobile frontend, which already contains the backend improvements. Preserve source data, design exports, and tests. Do not merge obsolete branches over it.

## Implementation plan

1. English display: test that the production API returns English recipe titles, instructions and ingredient names without changing quantities, nutrition, IDs or original source records. Add a reviewed translation overlay in `data/english_display.json`, applied to a copy in `app/presentation.py`. Resolve legacy saved titles in the mobile helper. Fix the desktop source-review renderer's missing-array error.
2. Shared demo access: test unauthorized requests (including photos and state mutations), login, expiration, logout, cross-origin writes, missing cloud configuration, request limits and model concurrency. Add a server-side passcode gate with signed HttpOnly cookies in `app/access.py`; protect all app/API content except login and health. Keep ordinary local development unchanged when no passcode is set. Single worker, shared workspace, no provider credentials in browser responses.
3. Deployment: opt-in `SEED_DEMO=1` in a Python startup entrypoint; seed only an empty workspace, using the teammate's deterministic starter and real validation tools. Test repeat startup does not overwrite saved records. Add a Render blueprint and precise deployment instructions. Surface demo data reset/shared-state limits in the login page.
4. Verification: run all Python and Node tests, exercise mobile and desktop pages, run real GLM text and image requests against isolated test state, perform an independent final review, and push the integration branch. A deployable commit is not a deployed service: external hosting remains unverified until account access and a live URL exist.

## Review focus

- Existing saved Chinese titles resolve without rewriting historical nutrition snapshots.
- Source changes cannot silently retain stale translations.
- Auth checks cover raw image and direct API calls, not only the entry page.
- Invalid/missing passcodes fail closed on Render; model overload returns a retryable response.
- Startup demo initialization preserves existing plans and never impersonates a live model.

## Execution ledger

- 2026-12-04: latest frontend c621d7d fast-forwarded into isolated integration branch. Newest commit contains 14 reference designs, not cloud access code. Existing scope and user instruction authorize direct implementation; no duplicate design approval requested.
- Review ruling: automatic seed applies only to an empty workspace, rather than every week without a plan. Existing profiles, historical approved plans and current drafts must survive startup; generating a new week remains a user action. Added a failing existing-profile/allergy startup test before the fix.

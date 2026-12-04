# Training check-in implementation plan — 2026-12-03

User-approved scope: confirmed training/rest targets, today's check-in, same-recipe remaining-portion proposal, explicit approval. No external datasets, clinical target calculation, training-intensity adjustment, new UI or autonomous saving.

Approach: extend existing Profile and deterministic tools instead of adding a second planner. Use optional daily overrides, a SQLite checkins table, and a monotonic activity revision for stale-proposal protection. Keep serving bounds, ingredient restrictions and full weekly budget checks. Retain original planned quantities for logged meals in grocery accounting (no invented refunds for uneaten portions).

Execution: inline using writing-plans / executing-plans / test-driven-development principles and an independent final review. Continue the isolated feature branch already approved for mobile integration.

- [x] Tests first: targets validation/fallback, daily assess and repair, actual-consumption projection, locks, no feasible solution, all meals logged, stale logs/checkins/plan, approval, cancel/revert check-in, persistence, legacy compatibility.
- [x] Profile.targets_for and for_day unify targets for core, quality, portion repair, weekly search and model prompt. Cached day options include target identity.
- [x] Implement deterministic adjustment search on unlogged slots only; actual snapshots + remaining portions determine current-day target compliance. Frozen meals are not rejudged by new per-meal energy distribution, but existing food/portion restrictions still apply. Other days and global checks remain enforced.
- [x] Store check-in and optional proposal atomically; log/check-in mutations advance activity revision. Approval rechecks inside a write transaction, requires current plan/observation versions and today's date; no relaxation of hard constraints.
- [x] Today returns effective day type/targets, check-in, planned/eaten/projected totals. Keep target override distinct from approved menu so declining a proposal does not erase a check-in.
- [x] Preserve new profile/calendar fields when existing desktop UI edits a saved plan. Add integration docs with exact requests/statuses and scope limits.
- [x] Run regression tests and independent review; 144 Python tests and 7 JavaScript tests passed. Commit and push the same feature branch as delivery; no main merge or live deployment.

Decisions: check-in POST requires plan_version like log writes. All three logged -> check-in only, no proposal. Repeated check-in replaces previous and invalidates old proposals. as_planned means scheduled profile day; rest/extra mean explicit rest/training. Intensity/soreness/energy are records only. Strict failure reports search failure, not proof of global infeasibility. Global activity revision conservatively invalidates an adjustment even for unrelated activity; users refresh/retry.

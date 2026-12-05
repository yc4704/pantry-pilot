# Training check-ins and daily adjustments

Check-ins use existing reviewed recipes and deterministic search. No external exercise database or GLM call is required. Targets are user-set, not inferred medical recommendations.

## Profile settings

```json
{"training_days":[1,3,5],"training_targets":{"kcal_min":1800,"kcal_max":2400,"protein_min":80},"rest_targets":{"kcal_min":1600,"kcal_max":2100,"protein_min":70}}
```

These numbers illustrate the API, not recommended intake. Training days use Monday=1 through Sunday=7 without duplicates. Either target set may be null, in which case the base daily targets apply. Existing profiles remain compatible. Save through the [profile API](backend-workflows-api.md), and pass confirmed settings when generating plans.

## Create or replace a check-in

`POST /api/checkins`:

```json
{"date":"2026-12-04","timezone":"America/New_York","plan_version":1,"result":"rest","intensity":null,"soreness":2,"energy":2}
```

The date must be local today and the version must match an approved plan. `result` is `as_planned`, `rest` or `extra` (training). Intensity is light/moderate/hard/null and must be null on a rest day. Soreness and energy are 1–3 or null; they are stored but do not alter targets. A later check-in replaces the previous one and invalidates its pending adjustment.

Responses include the check-in, day, planned/approved/new day types, reason and proposal:

- `unchanged_day_type`: no proposal; logging does not automatically compensate for a smaller eaten portion.
- `all_meals_logged`: no proposal; Today still shows the new target and difference.
- `review_adjustment`: a `kind=day_adjust` proposal that may pass or require changes.

`GET /api/checkins` accepts optional date/timezone and returns the record or null, including historical dates.

## Adjustment search

The tool first adjusts the original recipes within reviewed quarter-serving ranges. If that fails, it jointly searches recipes and portions for all remaining uneaten slots using the complete eligible catalog, up to 12,000 combinations. Eaten meals, other dates and original targets remain unchanged. Successful joint replacement reports `search.strategy=catalog_replacement` and `joint_remaining_meals:true`.

Checks compare actual eaten nutrition plus the new remaining plan. Eaten snapshots are never expanded back to full servings or retroactively resized. Past nutrition deviations are reported separately rather than blocking an otherwise valid current adjustment. Current/future checks, restrictions, portion policies, repetition and weekly budget still apply.

Whole-week proposal cost uses the plan's frozen pantry snapshot. Kitchen's remaining-purchase estimate uses current pantry and uneaten meals. These are distinct measures; eating half a meal does not imply a grocery refund.

## Approval and stale state

Proposals include changes, eaten/projected totals, before/after assessments, day-type overrides, source plan version and activity revision. Approve with `POST /api/proposals/{id}/approve` and `{"confirm":true}`. The same SQLite transaction rechecks versions, logs/check-ins, current date and catalog rules.

New logs, undo, another check-in or plan approval can invalidate a proposal with 409. Refresh and request a new adjustment instead of retrying an old approval. Failed checks return 422. Successful approval is idempotent. Skipping approval preserves the check-in but leaves the menu unchanged. `as_planned` restores the scheduled day-type intent; there is no separate delete-check-in endpoint.

## Display semantics

Today reports the check-in's effective target, full saved `planned` nutrition, actual `eaten` nutrition and `projected` eaten-plus-remaining nutrition. `/api/plans/latest` uses approved day-type overrides and current logs. Before an adjustment is approved, its target may therefore differ from Today. That difference represents pending approval.

For a saved daily adjustment, latest eaten/projected values are refreshed while `approval_snapshot` retains approval-time values. Reading does not rewrite history. A fetched proposal's original passed assessment is not a guarantee that a later approval will succeed.

## Validation

Tests cover target fallback, protected meals/dates, cross-day adjustments, stale proposals, undo, repeated check-ins, restart and infeasible requests. `scripts/check_training_checkin.py` uses isolated state and the real catalog without model calls. Its three historical scenarios are examples, not a representative success rate. Initial regression passed 144 Python and seven Node tests; [later high-target tests](search-and-fitness-verification.md) and [current verification](../VERIFICATION.md) supersede that count.

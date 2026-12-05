# Today and meal-log API

Current contracts for the integrated app. Related interfaces: [profile and plans](backend-workflows-api.md), [training check-ins](training-checkin-api.md), [pantry deductions and groceries](kitchen-swap-api.md).

## Dates and versions

`POST /api/proposals` and `/api/proposals/manual` accept optional `week_start` and `timezone` alongside their required fields. The week starts on Monday; `day=1..7` maps Monday to Sunday. Defaults use the selected timezone's current week, with `APP_TIMEZONE=America/New_York` when omitted. Results include `week_start`, `timezone` and `kind=week_plan`.

Preserve a plan's date and timezone when editing. Legacy undated plans are not rewritten automatically: Today can report `undated` when no dated plan/draft exists for the requested week. A user must review and approve a new dated proposal. `/api/plans/latest` is not a substitute for the version of the week being edited.

## GET /api/today

Optional query parameters are `date=YYYY-MM-DD` and `timezone=<IANA timezone>`. Without a date, the response describes local today.

| Field | Meaning |
|---|---|
| `plan_status` | `none`, `draft`, `undated` or `approved` |
| `date`, `timezone`, `week_start`, `day` | Requested calendar context |
| `plan_version` | Latest approved version for this week, required for log writes |
| `proposal_id` | Draft ID when the week has a draft but no approved plan |
| `targets` | `kcal_min`, `kcal_max`, display midpoint and `protein_min` |
| `planned` | Full saved menu nutrition |
| `eaten` | Actual recorded portion snapshots |
| `projected` | Eaten nutrition plus remaining uneaten meals |
| `meals` | Recipe ID, title, servings, planned nutrition, log and eaten nutrition |
| `violations`, `plan_violations` | Day-specific and whole-week issues |
| `editable` | Approved plan and requested date is today |
| `day_type`, `day_type_source`, `checkin` | Effective training/rest context |

The calorie midpoint is display-only. An unlogged meal has null `log` and `eaten`; it is not a confirmed zero intake. Without an approved plan, target/nutrition fields are null, meals are empty and editing is disabled. Approved means saved, not guaranteed to pass changed catalog/price checks. Fat and carbohydrate values have no independent targets.

## PUT /api/meal-logs

```json
{"date":"2026-12-04","timezone":"America/New_York","meal":"breakfast","portion":0.5,"plan_version":1}
```

`meal` is breakfast/lunch/dinner. `portion` is 0.25, 0.5, 0.75 or 1 relative to planned servings. Only local today can be written, using that week's current approved version. The response stores ID, date, meal, recipe, title, planned servings/nutrition, eaten nutrition, portion, plan version, timezone, UTC timestamp and `pantry_used`.

Updating a log's portion retains its original food/nutrition snapshot, even if the current plan differs. To record a different dish, undo the old log and log again. The current plan version authorizes the write; the saved snapshot still identifies its original version. Logging does not call an LLM or edit the menu. It adjusts pantry quantities atomically; see [deduction and undo rules](kitchen-swap-api.md).

## Read and undo

- `GET /api/meal-logs?date=2026-12-04&timezone=America%2FNew_York` returns an array. Historical reads are allowed; missing dates default to today.
- `DELETE /api/meal-logs` requires date, meal, plan_version and optional timezone as query parameters. Only today can be undone. Repeated deletion is safe. The response includes `deleted`, date, meal and `pantry_restored`.
- SQLite logs are unique by date and meal. Schema initialization preserves existing plans and proposals.

Invalid dates, timezones or portions return 422. Non-today writes, missing approved plans, stale versions and unavailable recipes return 409. Refresh Today after successful mutations or conflicts and ask the user to review the current state before retrying.

## Validation

Tests use temporary SQLite databases and fixed clocks. They cover legacy plans, midnight/DST boundaries, portion validation, snapshots, week lookup, stale versions, undo/relogging and shared budget issues. Initial calendar work passed 129 Python and five Node tests; that is a historical count. Current regression results are in [VERIFICATION.md](../VERIFICATION.md).

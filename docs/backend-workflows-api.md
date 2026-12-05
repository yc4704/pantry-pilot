# Backend workflows: profile, pantry, plans and chat

These FastAPI/SQLite contracts serve both interfaces on `feature/mobile-cloud-integration`. All requests use same-origin `/api/...` routes. The hosted demo uses a shared passcode-protected workspace, not individual user accounts. Credentials stay on the server.

## Profile and pantry

`GET /api/profile` returns `{version, source, profile}`. Before the first independent save, `version=0` and `source` is `latest_plan` or `default`. Defaults are form starting points requiring confirmation. A saved profile is independent of subsequent plans.

```json
{"version":0,"profile":{"budget":75,"kcal_min":1800,"kcal_max":2400,"protein_min":80,"pantry":[],"training_days":[1,3,5]}}
```

`PUT /api/profile` takes the structure above and replaces the complete profile. Fetch first and preserve unedited fields, including prices, exclusions and training/rest targets. Successful saves increment the version. Saving targets does not modify an approved plan.

`GET /api/pantry` returns `{version,source,items}`. `PUT /api/pantry` takes `{"version":1,"items":[{"ingredient_id":"...","quantity":500,"unit":"g"}]}`. It replaces pantry totals while retaining other profile fields; it is not an incremental purchase event. IDs and units must match `/api/catalog`. Unknown/duplicate ingredients or incorrect units return 422. Photo results require user confirmation before this write.

Profile and pantry share a version; stale writes return 409. Refresh and review before retrying. For a new plan, pass the confirmed profile to `/api/proposals`. Existing plans retain their profile snapshot for replacement checks. Meal logging separately deducts pantry quantities as described in [Kitchen API](kitchen-swap-api.md).

## Weekly plans

`GET /api/plans/week?week_start=2026-11-30&timezone=America%2FNew_York` returns `{week_start,status,plan,logs,draft_id}`. The week starts on Monday. Status is `approved`, `draft` or `none`; missing plans are null, never substituted from another week. Logs belong to that week and assessments reflect current logs. Use this endpoint for week navigation; `/api/plans/latest` remains the latest plan across all weeks.

## Single-meal replacement

```json
{"date":"2026-12-04","meal":"dinner","plan_version":1,"timezone":"America/New_York"}
```

Send this to `POST /api/proposals/replace-meal`. Optional `recipe_id` selects a catalog recipe; otherwise the tool searches for alternatives. Optional `week_start` must match the date. Only the selected uneaten meal may change, today or in the future, using the approved plan's timezone. Unknown recipes return 422; past/logged meals, stale versions and timezone conflicts return 409.

The response is a proposal with `kind=meal_replace`, `replacement_found`, `changes`, `before_assessment`, `assessment` and `search`. Changes include day, meal, original/new recipe IDs and before/after servings. Search examines up to 24 ranked recipes over reviewed quarter-serving choices and checks nutrition, restrictions, time, budget and repetition. It is not a global optimum guarantee.

A passing proposal still requires `POST /api/proposals/{id}/approve` with `{"confirm":true}`. A failed replacement has `replacement_found=false` and `status=needs_changes`; it cannot be approved merely because the original plan was valid. Approval rechecks state in a transaction. Intervening logs, check-ins, settings changes or plan approval can invalidate a proposal. A replacement that has become a past meal is rejected.

## Protected state and training adjustments

All save paths protect eaten meals and past dates. Correct an erroneous same-day log by explicitly undoing it before changing the meal. Date, timezone and approved day-type overrides are retained; only a training adjustment can change the selected day's type.

Past nutrition deviations are reported in `assessment.historical_deviations` rather than blocking a valid current adjustment. They are not reclassified as successes. Current/future nutrition, meal quality and other constraints still apply.

Training adjustment first searches portions of existing recipes, then jointly searches eligible recipes and portions for the day's remaining meals, up to 12,000 combinations. It preserves eaten meals, other dates and targets and does not call GLM. `search.strategy` is `portions`, `catalog_replacement` or `bounded_catalog_search`; joint replacement includes `joint_remaining_meals:true`. The last strategy denotes a search without a passing result. See [check-in contracts](training-checkin-api.md) and [unchanged-target results](search-and-fitness-verification.md).

## Ask Avo

`POST /api/chat` starts with `{"text":"Replace one meal","version":0,"timezone":"America/New_York"}`. A follow-up supplies `conversation_id`, the current version and text such as `"Dinner"`. Optional `date` selects a page date; the default is local today.

Responses include `conversation_id`, `version`, `action`, `text`, `context`, `proposal`, `requires_confirmation` and `model`. Actions are `summary`, `replace` or `clarify`. Ambiguity triggers clarification; the assistant has no approval tool. The user reviews changes and checks before pressing the approval button.

`GET /api/chat/{conversation_id}` restores the selected date, version, latest proposal ID and recent messages. Storage retains the latest 12 messages; the model receives at most eight prior context messages. Each turn allows one intent-model call and one replacement operation. Actual today and selected date are separate inputs.

GLM output must validate against `ChatIntent`. Backend tools produce numeric results and proposals; response explanations are English. Invalid model output or provider failure returns 503, invalid requests return 422 and concurrent state changes return 409. Conversation state and its proposal are committed atomically.

Chat supports plan summaries and reviewed single-meal replacement. It does not provide medical advice, change targets, approve plans or generate out-of-catalog recipes. Preference extraction and whole-week generation use `/api/interpret` and `/api/proposals` separately.

## Client handling and tests

Map Me to profile, Kitchen to pantry/groceries, Week to plans/week, Today to today/logs/checkins, and Ask Avo to chat. Handle loading, empty state, pending approval, 422 validation and 409 refresh explicitly. HTTP success alone does not mean a plan has been saved.

Tests cover resources, replacements, training fallback and chat. `scripts/check_backend_workflows.py` uses isolated state and an intent test double by default; `--live-glm` performs real calls. Historical initial live attempts were rate-limited or timed out, without changing approved plans. Later live checks are recorded separately in [VERIFICATION.md](../VERIFICATION.md).

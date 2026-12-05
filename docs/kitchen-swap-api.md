# Kitchen, meal swaps and remaining groceries

These interfaces extend FastAPI/SQLite without a model call. See [Today/log contracts](mobile-today-api.md), [replacement contracts](backend-workflows-api.md) and [mobile page map](mobile-frontend.md).

## Atomic pantry deduction

`PUT /api/meal-logs` and `DELETE /api/meal-logs` adjust pantry state in the same `BEGIN IMMEDIATE` transaction as the log. Required quantity for each ingredient is:

```text
source quantity × planned servings ÷ source servings × logged portion
```

The tool deducts `min(stock, required)`, skips absent items and removes zero-quantity rows. Ingredients whose canonical unit is `tsp` are treated as presence-only spices and are not deducted. Each log stores actual `pantry_used` entries with ingredient ID, amount and unit.

Updating a portion first restores the old `pantry_used`, then deducts the new amount. Undo restores exactly those recorded quantities and returns `pantry_restored`. Legacy logs without this field restore nothing; an updated legacy log deducts its new amount.

Every log mutation increments the shared profile/pantry version. Clients must refetch before saving settings. If no independent profile exists, logging materializes it from the plan/default source at version 1. A stale plan version rolls back both log and pantry changes.

## Verified swap options

`POST /api/proposals/replace-options`:

```json
{"date":"2026-12-04","meal":"lunch","plan_version":1,"timezone":"America/New_York"}
```

This is the replacement input without `recipe_id`; a nonempty ID returns 422. Optional `week_start` must match the date. The route creates neither a proposal nor a saved plan. It returns `current` and at most three distinct passing `options`.

Each option has recipe ID, title, servings, meal kcal/protein, minutes, projected day kcal/protein and estimated whole-week purchase cost. Minutes or cost may be null when unsupported. Cost uses the plan's frozen pantry, not the remaining-groceries view.

Search examines up to 24 ranked recipes, selects the best reviewed portion for each and sorts by portion difference, retrieval rank and cost. If fewer than three pass, fewer are returned; no match yields an empty array. Logged/past meals, stale versions and timezone mismatches return 409. Invalid input returns 422.

After selection, call `POST /api/proposals/replace-meal` with the chosen ID, then explicitly approve the resulting proposal. The backend repeats search/checks and revalidates state at approval. Option browsing is not a reservation.

## Remaining-week groceries

`GET /api/groceries?week_start=2026-11-30&timezone=America%2FNew_York` accepts optional Monday week start and timezone. It selects an approved plan's unlogged meals from today onward, using the plan's timezone and current profile pantry/prices. It does not apply complete-week coverage checks to this partial list.

Responses include week/timezone, plan version, settings version, budget, estimated cost, groceries and included meals. Grocery rows contain required quantity, pantry used, amount to buy, canonical unit, unit price, estimated cost, price basis and references to meals using the ingredient. Kitchen uses these references for its Today tag and meal context.

The API includes numeric spice rows; the mobile interface treats spices as presence-only and suppresses purchasing when present. Missing prices make the total null. No approved plan returns null plan version, empty arrays and zero cost. Scenario prices remain proportional estimates rather than package checkout prices.

## Validation

Regression tests cover full/partial deductions, restoring before rededucting, undo, absent/insufficient stock, spices, stale transactions, distinct passing swap options and agreement with replacement proposals. Grocery tests cover date/log filters and current pantry state. At this implementation stage, 200 Python and 13 Node tests passed. The deterministic seed example returned three lunch/dinner options and nine remaining meals with 49 grocery rows. These are historical examples; see [current verification](../VERIFICATION.md).

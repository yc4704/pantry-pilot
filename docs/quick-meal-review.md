# Quick-meal admission and failed-profile retest

Historical review, December 3, 2026. Six reviewed additions increased the catalog from 34 to 40 records and from 19 to 25 standalone options: five lunch/dinner choices and one breakfast. The source review count increased from 60 to 66.

| Meal | Source | Reviewed time and yield |
|---|---|---|
| Tomato egg rice | The Woks of Life | 10 minutes plus 5-minute assembly allowance; two eggs, 250 g tomato and 200 g cooked rice |
| Chicken broccoli rice | Omnivore's Cookbook | 25 minutes plus 5-minute assembly allowance; 1.5 source portions with 250 g cooked rice |
| Stovetop tuna casserole | MedlinePlus | 25 minutes; seven source servings, one cup / 155 g |
| Tuna veggie melts | MedlinePlus | 20 minutes; three servings, one whole English muffin each |
| Southwestern stuffed potatoes | MedlinePlus | 15 minutes using microwave; four half-potato servings |
| Breakfast burritos | MedlinePlus | 25 minutes; four whole burritos / eight source half-rolls |

The two Chinese-style meals use English-language primary recipe authors. Quantities, units, yields, alternatives and instructions were checked against source HTML and hashes. Ingredient states distinguish dry noodles, undrained tuna cans and already-cooked rice. Unquantified optional seasoning was omitted explicitly; quantified cooking oil was retained.

Tomato-egg nutrition was recomputed from archived USDA foods (666.9 kcal and 20.3 g protein for the reviewed plate). Chicken-broccoli combines 1.5 source-label portions and cooked rice (694 kcal, 44.225 g protein). Reheating/assembly allowances are authored estimates, not measured kitchen timings.

## Exact failed-profile retest

The original test settings were preserved: $60 budget, 1800–2400 kcal per day, at least 80 g protein, at most 30 minutes, peanut exclusion, Chinese cuisine preference and four pantry eggs.

Two provider HTTP 503 outcomes preceded a successful GLM run in 32.09 seconds. It used one model attempt followed by deterministic repair: ten recipe replacements and eleven total meal edits. The final draft used seven recipes, no recipe more than four times, passed all seven days and cost $48.74 under scenario prices. Daily energy was 1800.937–1844.437 kcal and protein 81.038–106.725 g. Both Chinese-style meals appeared. This single success is not a reliability estimate.

Evidence: `artifacts/practical-meals-20261203T223655Z.json`; preceding failures end in `223129Z` and `223441Z`. A separate archived-draft HTTP check passed at $48.12 and rejected zero-budget approval. The historical regression passed 106 Python and three Node tests. See [VERIFICATION.md](../VERIFICATION.md) for subsequent work.

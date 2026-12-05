# Meal-data contract proposal, v0.2

Historical design proposal, December 2, 2026. This is not the implemented API schema. The running app uses one reviewed recipe ID per meal slot, including authored combination records. Dynamic multi-component templates and cooking-batch leftovers are not implemented. See `/docs` and [backend contracts](backend-workflows-api.md) for current interfaces.

## Recipe and food identity

| Field group | Proposed contract |
|---|---|
| Identity | Stable ID and revision; titles are not unique keys |
| Provenance | Source URL/ID, raw path/hash, collection date, license basis and attribution |
| Raw ingredients | Original quantities, units, modifiers and alternatives |
| Parsed ingredients | Source-line index, food ID, quantity/range, unit, required/optional flag, variant and conversion evidence |
| Yield | Original text, value and unit; a yield of three cups does not imply three people |
| Nutrition | Value, unit, per-serving/per-100g/per-recipe basis, source, applicable variant and status |
| Time | Active, cooking, passive and elapsed time separately; unknown is null and overlapping steps are not blindly added |
| Meal role | Breakfast/lunch/dinner/snack and whole-meal/protein/staple/vegetable/side/drink, with review evidence |
| Portions | Reviewed minimum, maximum, step and rationale, distinct from source yield |
| Restrictions | Present, absent from ingredient list or unknown, with evidence |
| Readiness | Separate quantity, nutrition, price and complete-meal review states |

Preserve unspecified amounts as unknown, ranges as ranges and alternatives as distinct variants. Keep quantified oil even when used for cooking. A source label for one variant cannot automatically describe another.

Food IDs distinguish raw/cooked/drained state, edible portion and relevant brand or SKU. Same-dimension conversions such as g to kg are deterministic. Cups to grams, whole pieces to grams and dry-to-cooked yields need ingredient-specific evidence.

## Meals and cooking batches

A proposed `MealTemplate` describes reviewed combinations. A `MealInstance` would contain day, slot, template, components with recipe/variant IDs and consumed servings, lock state and revision. Every component must respect its portion policy. Meeting role or energy rules is not a clinical nutrition guarantee.

A separate `CookBatch` would track prepared servings, scheduled consumption, leftovers and availability dates. Ingredients are counted once per preparation batch, while nutrition follows actual consumption. Until such a ledger exists, the product must not claim automatic leftover management.

## Prices, pantry and events

Price quotes require food ID/SKU, currency, location/store, observation date, source, package size and quote type: scenario, observed or user quote. Proportional ingredient cost differs from package-rounded checkout cost; the latter remains unknown without package data.

Pantry quantities require a food ID, unit and confirmation date, with optional expiry. Quantities cannot become negative. Proposed events distinguish purchasing, cooking and planning: a draft or approved plan does not itself consume food. The current app's implemented deduction event is meal logging, described in [Kitchen API](kitchen-swap-api.md).

## Results and agent operations

The proposed result taxonomy separates feasible, proven infeasible, incomplete search, insufficient data, model error and awaiting confirmation. A proof of infeasibility must state the catalog, variable bounds and constraints. A timeout is not such a proof.

Retain catalog and price snapshots, profile version, trace and change diff. Suggested agent operations are preference parsing, candidate retrieval, plan solving, replacement, checking and explanation. A model may explain tool results but must not silently change confirmed restrictions or budget.

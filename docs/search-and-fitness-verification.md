# Search recovery and complete-meal expansion

December 4, 2026. The changes address two distinct failures found in the [baseline diagnosis](screenshot-target-diagnosis-2026-12-04.md): search discarded feasible weekly combinations, and the old catalog could not reach the highest calorie target within reviewed portions. All four target ranges were preserved.

## Search changes

The fast beam search remains the first path. A bounded diversity backtracking fallback explores up to 5,000 nodes and 500,000 candidate scans. Deterministic repair can expand beyond the model's 18-item shortlist while preserving hard filters. Final verification and user approval remain required. The search is bounded, not globally optimal.

Training-day adjustment now jointly searches recipes and portions for uneaten slots, up to 12,000 combinations. It leaves eaten meals, other dates and targets unchanged. Parent and variant recipes share family counts so new combinations cannot bypass repetition policies.

## Eight authored combinations

The supplement adds three breakfasts and five mains. These combine reviewed parent recipes with weighed USDA additions; they are not new published source recipes. Production totals are 56 records, 41 standalone options and 167 ingredient records.

| Complete meal | kcal | Protein (g) | Minutes |
|---|---:|---:|---:|
| Tofu vegetables with toast and milk | 654.0 | 42.5 | 25 |
| Breakfast burritos with milk and banana | 841.0 | 36.1 | 30 |
| Banana split with Greek yogurt and almonds | 751.7 | 38.7 | 10 |
| Tuna casserole with black beans | 858.0 | 46.3 | 30 |
| Tuna veggie melts with black beans | 798.0 | 53.3 | 25 |
| Stuffed potato with chicken and almonds | 818.7 | 57.4 | 20 |
| Turkey rice stir-fry with chicken and almonds | 849.8 | 63.3 | 25 |
| Tomato egg rice with chicken | 794.6 | 53.2 | 25 |

Reviewed portions are 0.75 or 1 plate. Nutrition equals scaled parent-label values plus USDA nutrient values for explicit added grams. The tomato-egg plate includes 300 g cooked rice, explicitly adding 100 g rather than inflating the parent's source portion.

Parent hashes, USDA identifiers, grams, portion policies and exclusions are retained. The reference extract contains eight foods and supports seven new ingredient identities. Cooked-food prerequisites and a five-minute assembly allowance are explicit. Times were not measured in a kitchen, and prices remain classroom assumptions.

## Unchanged-target regression

Four targets × unrestricted/30-minute filter × shortlist/full eligible pool yielded **16/16 passing deterministic scenarios**, checked independently for arithmetic and meal policies. All used budget $75, empty pantry and no exclusions.

| Daily target | Seven-day kcal range, 30-minute shortlist | Minimum protein | Scenario cost |
|---|---:|---:|---:|
| 1700–2300 kcal / 90 g | 1992.6–2010.6 | 98.6 g | $52.96 |
| 1800–2400 / 90 g | 2068.5–2118.9 | 107.7 g | $53.34 |
| 2000–2600 / 100 g | 2176.3–2305.9 | 109.7 g | $55.51 |
| 2300–2900 / 110 g | 2326.6–2548.8 | 113.8 g | $58.50 |

The original-catalog 1800–2400/90 g search miss is recovered, while an empty-pantry zero-budget request still fails. Rest-to-training tests cover a change from 1500–2000/75 g to 2300–2900/110 g both before any meal is eaten and after breakfast is logged.

The historical regression passed 180 Python and seven Node tests. API integration used isolated state and an explicitly identified model test double, including approval and oversized-plate rejection. These are tool/data results, not a new live-GLM success rate.

Rebuild with `python -m data_import.promote_fitness_meals`; the committed reference extract avoids a large USDA download. Dated `artifacts/` results contain the post-search, fitness and quick30 evidence. See [VERIFICATION.md](../VERIFICATION.md) for later integration and hosted checks.

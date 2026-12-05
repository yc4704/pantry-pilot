# Unchanged-target feasibility diagnosis

Historical baseline: December 4, 2026, before search repair and the fitness supplement. Results describe that catalog and policy version, not the current application's limit. The original screenshot did not include a full profile; controlled tests used budget $75, empty pantry, no exclusions and no cuisine preference, with unrestricted and 30-minute variants. No GLM calls were used.

## Baseline results

| Daily target | Shortlist search | Full eligible search |
|---|---|---|
| 1700–2300 kcal / at least 90 g protein | Passed, $49.91 | Passed, $52.71 |
| 1800–2400 / 90 g | Failed on day 7 | Passed, $51.42 |
| 2000–2600 / 100 g | No daily candidate | 16 daily combinations, no valid week |
| 2300–2900 / 110 g | No daily candidate | No daily candidate |

Costs are scenario estimates. The complete filtered pool contained 37 candidate records, not 37 standalone meal options. Enumeration used legal quarter-serving ranges, meal-energy rules and family constraints.

For 1800–2400/90 g, backtracking found a full week in the same shortlist: 1804–1914.534 kcal/day, protein 90.225–95.25 g, cost $50.49 and maximum repetition four. Under the 30-minute filter, both original searches failed on day 7, while backtracking found a $44.57 week at 1811.5–1970 kcal and 90.225–95.975 g protein. The beam width of eight and 32 expansion limit discarded paths needed for later variety: this was a search miss, not simply missing data.

For 2000–2600/100 g, every feasible daily combination required the same breakfast burrito, so the four-repeat cap prevented a seven-day solution. Only two daily combinations remained under the 30-minute filter.

For 2300–2900/110 g, the highest legal daily energy was **2068.75 kcal**:

```text
Breakfast burritos: 3 × 210 = 630 kcal
One-pan spaghetti: 3 × 240 = 720 kcal
Salmon with parsnips: 1.25 × 575 = 718.75 kcal
Total: 2068.75 kcal
```

Improving search alone could not reach the 2300 kcal lower bound in that catalog. Reviewed complete meals or explicitly quantified additions were required. This bound is historical and does not apply after the fitness supplement.

## Reproduction and follow-up

Use `scripts/diagnose_screenshot_targets.py` for the baseline and its 30-minute option, and `scripts/diagnose_week_backtracking.py` for reference witnesses. Dated baseline, quick30 and backtracking artifacts retain exact inputs and results. A failed search does not establish global infeasibility beyond the enumerated catalog and policies.

The [follow-up verification](search-and-fitness-verification.md) documents bounded backtracking, eight reviewed meal combinations and tests with all original targets unchanged.

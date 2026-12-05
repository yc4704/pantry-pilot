# Recipe review: internal batch 2

Historical review, December 3, 2026. Twenty-three records from the existing 612-candidate archive were reviewed without collecting another corpus. Eight meals were admitted and fifteen remained blocked. All 23 source hashes were checked.

The catalog grew from 40 to 48 records, from 25 to 33 standalone options and from 145 to 160 ingredient records. Review history reached 89 events across 87 distinct sources. These counts precede the fitness-meal expansion.

| Admitted meal | Time treatment |
|---|---|
| Banana split | 5 minutes |
| Hot peaches | 15 minutes |
| Veggie skillet eggs | Unknown total; source header conflicts with steps |
| Salmon pasta | 30 minutes |
| Turkey salad | Unknown total; chilling retained |
| Turkey rice stir-fry | 20 minutes; precooked ingredients required |
| Tomato egg rice | 15 minutes plus 5-minute authored assembly allowance |
| Zucchini egg rice | 15 minutes plus 5-minute authored assembly allowance |

The tomato variant fixes two eggs, 8 ml oil and 1.5 g salt. The zucchini batch uses 500 g zucchini, 100 g tomato, three eggs, 10 ml oil and 6 g salt for two servings, with 200 g cooked rice per plate. USDA-based estimates are identified separately from source facts. Source calorie estimates with an unclear basis are not used.

Blocked records include unquantified oil, missing egg amounts, ambiguous package sizes or yields and unknown cooling time. A recipe with unknown total time fails an explicit time-limit filter. The review does not reinterpret high-salt source recipes as low-sodium meals.

## Coverage and verification

At the development profile of 1800–2400 kcal and at least 80 g protein, the 30-minute pool increased from three to six breakfasts and from six to ten choices in each main-meal slot. Milk-excluded quick breakfasts increased from zero to one, still insufficient for seven days under the four-repeat cap. Variants in the same family share a repetition cap.

All eight new records passed HTTP checks. Two archived drafts repaired deterministically at scenario costs of $48.91 and $41.22. Zero-budget approval returned 422 without changing saved state. No new GLM calls were made. The historical regression passed 112 Python and three Node tests.

Rebuild with `python -m data_import.promote_internal_batch2`. Run `python scripts/check_internal_batch2.py` against a rebuilt local app. Source facts and decisions are in `data_import/cleaned/internal_batch2_source_facts.json` and `internal_batch2_review.csv`; evidence is in `artifacts/internal-batch2-verification.json`.

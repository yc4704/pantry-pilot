# Initial data-readiness audit

Historical snapshot: December 2, 2026, before the 612-candidate import. This audit established the distinction between numerical feasibility and usable meals. Current implementation and data are described in the [README](../README.md).

The original nine usable recipes were enough to test mechanics but did not establish product coverage. No user interviews were conducted for this audit; target users, acceptable repetition and initial scenarios were product assumptions.

## Feasibility findings

`python -m research.data_foundation.audit_current` enumerated quarter-serving choices under the old 0.25–4 serving range and repeated one day seven times. It used no model and checked witnesses with independent arithmetic.

| Development scenario | Breakfast / lunch / dinner candidates | Restricted-search result | Scenario cost |
|---|---|---|---|
| Standard targets | 3 / 7 / 6 | Witness found | $29.38 |
| $35 budget | 3 / 7 / 6 | Witness found | $26.71 |
| At most 30 minutes | 2 / 3 / 2 | Witness found | $26.71 |
| Peanut exclusion | 3 / 7 / 6 | Witness found | $29.38 |
| Zero budget, empty pantry | 3 / 7 / 6 | No witness found | — |
| Chinese preference | 3 / 7 / 6 | Numerical witness; cuisine unmet | $26.71 |
| Milk exclusion | 1 / 2 / 2 | No witness found | — |
| Soy exclusion | 1 / 4 / 4 | Witness found | $29.49 |
| Milk and soy excluded | 0 / 1 / 1 | No breakfast candidate | — |

One low-cost witness had a 22.5 kcal breakfast and large macaroni portions later in the day. It passed the old daily checks but was not a usable meal plan. The audit therefore motivated complete-meal eligibility and realistic portion policies. A search miss was not a global infeasibility proof; zero breakfast candidates was a specific coverage gap. Prices were hypothetical throughout.

## Source decisions

Food.com had 522,517 locally audited records, no reliable independent unit column and quantity/ingredient arrays misaligned in 77.99% of records. It remained a discovery source rather than a production arithmetic source. MedlinePlus was prioritized for explicit quantities, yields and nutrition labels. HowToCook was selected for Chinese candidates requiring individual review. RecipeNLG lacked independent yield/nutrition fields for this use case. USDA FoodData Central supplies nutrient references, not recipes or retail prices.

Sources: [MedlinePlus recipes](https://medlineplus.gov/recipes/), [content use](https://medlineplus.gov/about/using/usingcontent/), [HowToCook](https://github.com/Anduin2017/HowToCook), [RecipeNLG](https://huggingface.co/datasets/mbien/recipe_nlg/blob/main/README.md), [USDA documentation](https://fdc.nal.usda.gov/data-documentation/).

## Admission principles

The proposed stages were discovered, raw saved, parsed, needs review, computable candidate and reviewed meal. Quantity, nutrition, price and complete-meal readiness must be separate states. Missing information stays unknown; an unspecified amount is not converted to grams by a model. A dinner tag alone does not make a complete dinner.

Priorities were breakfasts, quick complete mains, milk/soy alternatives and quantifiable Chinese combinations. The suggested coverage target of three options per slot and two alternatives after locking other meals was a design goal, not a passed release criterion. The [meal contract](meal-data-contract.md) and [evaluation protocol](evaluation-protocol.md) retain the proposed scope; subsequent imports and implementation are documented separately.

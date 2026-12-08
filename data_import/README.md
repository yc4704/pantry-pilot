# Recipe sources, cleaning and promotion

The production catalog combines `data/recipes.json` and five supplements: `reviewed_supplement.json`, `quick_supplement.json`, `internal_batch2.json`, `fitness_supplement.json` and `plant_supplement.json`. It contains 64 records, 49 standalone planning choices and 184 ingredient records. The plant supplement adds three breakfasts and five mains. They are app-authored recipes with USDA ingredient-level nutrient arithmetic.

The archive preserves import-time candidate states. Final planning admission comes from explicit promotion rules and portion policies. See [the latest search/data results](../docs/search-and-fitness-verification.md).

## Files

| Path | Purpose |
|---|---|
| `../data/recipe_library.sqlite` | Queryable recipes, ingredient lines, review issues and import metadata |
| `cleaned/recipe_catalog.csv` | Candidate overview with source and readiness fields |
| `cleaned/recipes.jsonl` | Parsed records including original ingredient text and unresolved issues |
| `cleaned/review_queue.csv` | Record-level review issues |
| `cleaned/next_review_batch.json` | Frozen initial batch of 40 MedlinePlus and 20 HowToCook records |
| `cleaned/reviewed_60.csv` | Initial review decisions |
| `cleaned/internal_batch2_review.csv` | Decisions on 23 further candidates: eight admitted, fifteen blocked |
| `cleaned/summary.json`, `cleaned/verification.json` | Import statistics and validation output |
| `raw/`, `download_manifest.json` | Original files, licenses, URLs, dates, hashes and pinned Git/blob checks |

Original Chinese text and paths are retained as source evidence. English app presentation uses a separate reviewed overlay. Translations do not replace raw records or change numeric facts.

## Candidate counts and readiness

The import contains 613 source documents: 238 MedlinePlus and 375 HowToCook Markdown files. One example template is quarantined, leaving 612 searchable candidates. The HowToCook collection includes multiple cuisines; these are not 374 verified Chinese meals.

MedlinePlus has 233 complete four-macro labels. Five records have missing fields or unit problems. `quantity_structure_ready` means the parser found no recognized quantity-line ambiguity; it does not certify food identity, prices, restrictions or portion suitability. HowToCook calorie estimates have no uniformly usable basis and remain source metadata. Sixty-nine possible serving statements require review rather than automatic conversion to serving counts.

Imported candidates initially have `planning_ready=false`. Links to the original ten curated records do not create additional production recipes. Later promotion files record individual admission decisions.

## Query and reproduce

```sh
python scripts/query_recipe_library.py --query chicken --source medlineplus --nutrition-label --limit 5
python scripts/download_recipe_sources.py
python -m data_import.clean_recipes
python -m data_import.export_catalog
python -m data_import.verify_library
python -m pytest tests/test_recipe_import.py -q
```

```sql
SELECT title, servings, kcal, protein_g, source_url
FROM recipes WHERE source='medlineplus' AND nutrition_label_ready=1;
```

Source text supports discovery; budget and grocery arithmetic require separate admission. Cleaning runs offline against saved snapshots and rebuilds the candidate database without modifying user plans. Downloading requires network access and reuses verified files.

The HowToCook snapshot is pinned to `58c1b9af7900a9489c340bca39ef94a9a62314b1`. A new snapshot should use another import version. USDA references use SR Legacy April 2018, with hashes and food mappings retained. External recipe images were not downloaded.

Production builders are `python -m data_import.promote_reviewed`, `python -m data_import.promote_quick`, `python -m data_import.promote_internal_batch2` and `python -m data_import.promote_fitness_meals`. Check each builder's required source files before running. The fitness builder supports the committed `data/usda_fitness_reference.json` extract and does not automatically download a large archive.

Run `python -m data_import.promote_plant_meals` to rebuild the plant supplement from the local USDA archive
or the committed `data/usda_plant_reference.json` extract. Each recipe uses one weighed plate and an explicit
0.75–1 portion policy. Preparation state matches each USDA entry. Estimated assembly times assume ingredients
are already cooked where specified. Prices are classroom assumptions, and the recipes have not been kitchen-tested.

## Attribution and licenses

Source: MedlinePlus, National Library of Medicine. The saved [recipe directory](https://medlineplus.gov/recipes/) and [content-use policy](https://medlineplus.gov/about/using/usingcontent/) identify Healthy Recipes as public-domain content requiring attribution. Original contributor credits, including Food Hero, are retained. This does not extend to unrelated sites or external images.

The pinned [HowToCook](https://github.com/Anduin2017/HowToCook) license is retained under `raw/`; the repository uses the Unlicense. Source preservation does not validate health claims or calorie estimates. Those estimates are excluded from production calculations unless separately supported.

# MVP data card — 2026-12-02

**Scope notice:** This card documents the original ten-record base only. The current app loads six supplements, including `plant_supplement.json` and `pantry_supplement.json`. The combined catalog contains 64 records, 49 standalone meal options, and 186 ingredient records. The eight plant-based plates are app-authored and use weighed ingredients with locally archived USDA SR Legacy data. The pantry supplement adds raw apple and avocado in grams, with explicit edible-portion references; it adds no recipes or inferred whole-fruit weights. See [catalog sources and preparation limits](../data_import/README.md). The original records and historical description below are retained for reproducibility.

## What this release contains
10 manually curated recipe records and 62 ingredient identities for a classroom meal-planning prototype. **Nine recipes are eligible for computed plans.** Applesauce French Toast is retained for source inspection but excluded from planning because its cooking oil amount is unspecified. Primary pages are NIH/NLM MedlinePlus Healthy Recipes, which credit Oregon State University Food Hero. These are not Food.com records and are not USDA FoodData Central ingredient-level calculations.

The earlier Food.com audit found missing units and ingredient/quantity alignment errors. That raw dataset remains outside this application. An independent MyPlate mirror was not used as an authoritative USDA source. The base records use directly inspected MedlinePlus pages.

## Verified and derived fields
- Each recipe's URL, complete quantified ingredient list, stated number of servings, per-serving calories/protein/carbohydrate/fat, and total time were read from its source page.
- Ingredient quantities describe the **whole source recipe**, not one serving. Scale by requested servings/source_servings.
- Nutrition values are the source's rounded recipe labels. They are approximate, not independently recomputed, and cannot verify their own scientific accuracy. Recipe alternatives and branded products may change actual nutrition.
- Instructions are brief paraphrases, not copies of entire articles. Consult source pages for details.
- Meal-slot labels and general cuisine tags are project annotations, not source taxonomy or verified cultural classifications.
- minutes means total recipe time. Overnight oatmeal is 375 minutes, including at least six hours chilling. Rice with Chicken and Vegetables uses 65 minutes, the upper end of the stated range.
- Source portions are often small: one slice of toast or one cup of a dish. One catalog serving is **not necessarily a complete meal**.

## Quantities, units, and inventory
Units are retained or converted only where explicit: 1 US tablespoon=3 US teaspoons; can labels retain their stated net quantity. No generic cup-to-gram conversions, dry-to-cooked conversions, or edible-yield estimates are performed.
Cooked bulgur and cooked brown rice are distinct inventory products, with simulated prices per cooked cup. The application cannot turn uncooked pantry rice into available cooked rice automatically.
Pinto beans use count units: one count is one 15.5-ounce can before rinsing/draining. This avoids calling the label's net mass the drained bean mass.
Grated cheddar uses ounces. Vegetarian chili's 3/4 cup is normalized to 3 oz using the same food's explicit 1 1/4 cup=5 oz equivalence in the source skillet-mac-and-cheese recipe. This is approximate packing-density equivalence, recorded rather than hidden.
Whole onions and chopped onions intentionally have distinct IDs because no reliable size-to-volume conversion was supplied.
Applesauce French Toast's source says to grease the pan without an amount. No amount was invented. `quantities_complete=false` excludes it from retrieval, editable menu choices and valid computed plans, so it cannot silently produce an undercounted budget result.
Alternative choices are recorded in each data_notes field. Optional added toppings are excluded unless explicitly included.

## Prices — entirely simulated
**Every price_per_unit is an authored USD classroom scenario, not an observed market price, USDA ERS value, BLS quote, store API quote, or real purchase estimate.**
The field price_basis states this on all 62 ingredients. source_url identifies the recipe containing the ingredient, **not a price source**. Water is assigned zero incremental scenario cost.
Totals measure prorated ingredient need after pantry subtraction. They exclude package-size rounding, tax, delivery, seasoning brands, cooking energy, and the unspecified pan grease above.
Use these prices to test budget constraints and arithmetic. Do not claim real-world savings or price accuracy. Replace with dated observed quotes before a production or real-budget study.

## Allergen annotations and limits
Allergens were manually derived from named ingredients. Milk/egg/wheat/soy/sesame are represented where present. Bouillon is conservatively marked soy and wheat because no particular product label is specified.
An empty array means no listed major allergen was identified in the recipe's named ingredient, **not a certification of allergen-free manufacturing**. Flour, bread, pasta, sauces, dairy products and seasoning blends require actual package checks. Cross-contact, brand variation and unlisted compound ingredients are not verified.
Do not describe dietary filtering as clinical allergy safety.

## Scope and suitability
This small library supports retrieval, portion scaling, pantry accounting, deterministic checks and debugging bounded model revisions. It is not a balanced representative food dataset, a model-training corpus, or sufficient evidence of nutritional adequacy.
It has limited cuisines and too few dishes to guarantee diverse seven-day menus. Nutritional infeasibility must be reported; do not silently relax targets to make a demo succeed.
At the initial base-curation stage, `sources/verified_source_records.json` stored structured evidence from source pages rather than full HTML. The later import added archived source files under `data_import/raw/`; see the import guide for hashes and licenses.
A separate cross-check matched overnight-oatmeal, rice-with-chicken-and-vegetables, tofu-scramble and beef-and-broccoli against their source pages, including servings, total times, ingredients and four nutrition fields. Other base entries were reviewed once during curation.


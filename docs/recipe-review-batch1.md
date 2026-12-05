# Recipe review: initial 60-source batch

Historical review, December 3, 2026. This report describes the first 40 English and 20 Chinese source records, not the current catalog totals. Current counts are in the [data card](../data/DATA_CARD.md).

## Admission decisions

Nineteen source recipes were admitted: 16 English and 3 Chinese. Fifteen were used in planning and four were component/reference records. Five explicitly authored combinations were added. Twenty-four English and seventeen Chinese candidates remained blocked. The resulting catalog had 34 records and initially 23 options; later portion/meal policies narrowed eligibility.

The review retained source quantities, units, yields, instructions and hashes. Source nutrition labels were used only for the corresponding recipe branch. Chinese variants used documented USDA SR Legacy estimates rather than unqualified source calorie estimates.

## Chinese variants and assumptions

- Stir-fried cauliflower: a two-serving batch with 300 g cauliflower, 3 g garlic, 15 ml oil, 3 g salt and 50 ml water. Canola oil is the selected variant. A complete plate adds 250 g cooked rice and two large boiled eggs to half the vegetable batch.
- Sugared tomatoes: 200 g tomatoes and 20 g sugar divided into two source servings, with cooked rice and eggs in the authored plate. The approximate source weight and uncertain peeling loss remain disclosed.
- Meat-sauce pasta: 180 g dry pasta, 80 g minced meat, 150 g onion and 300 g sauce for two servings. The selected 85%-lean beef, generic marinara and 10 ml oil are explicit variant choices, not claimed source nutrient facts.

The USDA extract contains 11 foods. Conversion assumptions include a 3 g garlic clove, 50 g edible egg and oil density derived from 218 g per cup. These estimates do not model cooking retention. Missing oil amounts, unresolved package sizes, contradictory units and unclear yields remain blocking issues.

## Verification at this stage

The historical run passed 58 Python tests plus HTTP, browser and Docker checks. A manual plan contained 1865.9 kcal and 91.7 g protein per day; scenario cost changed from $61.73 to $60.53 with pantry cauliflower. Replacing a meal changed cauliflower demand from 1575 g to 1350 g and the amount to buy from 1275 g to 1050 g.

A single Qwen smoke check took 122.7 seconds. Its initial 14 violations required 21 portion repairs; the repaired plan cost $43.66 under scenario prices and was repetitive. This is not evidence of general recommendation quality.

Rebuild with `python -m data_import.promote_reviewed`. Review decisions are in `data_import/cleaned/reviewed_60.csv`; historical evidence is in `artifacts/promoted-http-check.json` and `artifacts/promoted-ai-check.json`.

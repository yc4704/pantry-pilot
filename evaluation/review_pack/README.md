# Human evaluation handoff

## Current status

Templates are prepared; photo labels and human ratings are not completed results. Do not count blank rows as tests or assign model-generated scores to human reviewers.

## Photos (25 planned)

Fill photo-labels.csv before running recognition. Use five photos per category. Use photos you own or have permission to use, with no private people or documents. The labeler lists clearly visible ingredients and preparation state without seeing model results. Mark genuinely ambiguous items separately; agree on English synonyms before scoring. Do not infer grams from photos. Keep original photos outside public Git unless permission is explicit.

For each actual run, retain the raw response, latency, failure code, and human-matched true positives, false positives and false negatives. Report precision and recall with their denominators. Report API failures separately and include them in end-to-end completion. No-food cases should return an empty list; report their false-positive rate separately. Inventory testing must include correction, explicit confirmation, then reloading inventory to check quantities and units.

v1 adds `correct_ingredient`: for every item the app shows grey (not matched to a recipe ingredient), write the catalog ingredient it should have been, or `other` if keeping it as other food is right, or `none` if it isn't food. This gives the real-photo recovery rate (grey items recovered by a suggestion or by "keep as other food").

## Meals (three plans, three independent reviewers)

The three plans are two saved baseline weeks (standard, quick_fitness) and one v1 day (v1_day) that contains a user's own dish and a logged off-plan item; the v1 day replaces the earlier uncovered_cuisine week. For v1_day leave repetition blank.

Read meal-review-packet.md and fill meal-ratings.csv independently. Leave unknown judgments blank rather than guessing. After collecting responses, summarize counts, median/range and concrete objections; this small convenience sample does not represent all users. Do not change or replace poorly rated plans before recording feedback. Keep the original evidence and rerun the same cases after fixes.

## Scope

These materials support a classroom development study. They do not establish clinical nutritional suitability or real-world population accuracy. Instructions and templates are English; reviewers may provide original-language comments where needed.

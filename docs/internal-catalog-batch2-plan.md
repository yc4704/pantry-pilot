# Internal catalog batch 2

Scope: use the existing 612 source candidates, preserve raw imports, and promote only explicitly reviewed variants. No external recipe generation or planner-policy relaxation.

1. Review source ingredients AND instructions, yields, alternatives, total time and nutrition evidence. Record blocked candidates as well as accepted ones.
2. Add a reproducible review overlay loaded by the existing catalog loader. Preserve canonical ingredient identities, allergens and family exclusions. Distinguish source portions from app-authored meal combinations.
3. Verify quantities, source hashes, USDA arithmetic, aliases, time exclusions, actual retrieval and weekly planning. Run the existing regression suite. Refresh the local app and verify the live catalog/manual assessment if available.
4. Write a concise data report, including unresolved coverage. Final independent review per executing-plans skill.

Rulings: no numerical target overrides evidence; no imputed missing oil, meat size or total cooking time. Existing audit artifacts are preserved. Current limited breakfast coverage may remain insufficient for a whole restricted week; do not represent a single new option as complete coverage.

Progress: completed source review (23), generation (8 accepted / 15 blocked), production loading, regression tests and real local HTTP checks. Two preserved historical scenarios passed numerical and practical checks, selecting new meals; saved plans unchanged. No fresh GLM calls.

Final review: fresh read-only reviewer checked all eight accepted source files and hashes. Fixed two important findings: fruit alias exclusions and omitted salad chilling. New regression failed before fixes and passed afterward. No deferred findings. Ruling: total salad time remains unknown rather than treating pre-chilled ingredients as an implicit user promise; it stays out of timed planning.

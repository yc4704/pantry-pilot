# Planner and inventory verification — 2026-12-08

## Changes

The weekly search keeps the same ranking, stable tie ordering, candidate pool, beam width, portion limits and validation rules. It now checks feasibility in ranked order and stops after the same eight feasible branches. No nutrition targets were lowered. The response includes separate search and model-selection timings.

Kitchen ingredient tiles now open a quantity editor. Saving replaces the current total instead of adding to it. Zero removes the stock entry. The editor reloads current stock when opened and rejects conflicting changes to the same ingredient.

## Local evidence

| Check | Result |
| --- | --- |
| Demo search, unprofiled single-run comparison | 5.470 s before; 2.159 s after, approximately 61% less search time. This is not a hosted latency guarantee. |
| Ranking regression | All 21 meals exactly match the pre-change fixture; final assessment passes. |
| Search work | 699,554 ranked options; 1,352 feasibility checks in the measured demo run. |
| Mobile quantity UI | 120 g to 95.5 g persisted after reload; shopping deficit updated to 24.5 g; negative quantity rejected. |
| Concurrent edits in two browser tabs | A stale save was rejected. Closing and reopening displayed the newer 80 g total. Test stock restored to 120 g. |
| Replacement approval | API test checks the saved plan matches the approved proposal and a fresh Today request returns the same dinner and portion. |

The first full-suite run had 450 passes and one fixture-path failure because the fixture was moved while that process was running. The corrected fixture location is `tests/fixtures/planner-baseline-20261208.json`. A clean rerun passed all **451 Python tests** in 245.49 seconds, with one existing Starlette/AnyIO deprecation warning. All **50 JavaScript tests** passed. `git diff --check` passed.

## Remaining limits

Model selection still has its existing timeout and validated fallback. This change reduces search overhead; it does not guarantee low latency from the external provider. Render's free instance may also be slower than the development machine. Hosted generation, quantity persistence and confirmed replacement persistence must be checked after deployment.

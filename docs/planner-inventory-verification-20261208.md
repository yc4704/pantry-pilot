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

Model selection still has its existing timeout and validated fallback. This change reduces search overhead; it does not guarantee low latency from the external provider. Render's free instance may also be slower than the development machine. These checks do not replace a broad model-effectiveness evaluation.

## Hosted verification

Code revision `113dd5e` was pushed to `feature/v1`. Render did not immediately start an automatic deployment, so the latest commit was deployed manually: `dep-dcc9c8u8bjmc73drgqeg`, started December 8 at 18:43:31 EST. Startup completed at 18:44:13; the service reported Live at 18:44:17, with successful health checks. The existing URL and Free compute plan were retained.

| Hosted UI check | Observed result |
| --- | --- |
| Kitchen quantity editing | Replaced peeled banana stock with 95.5 g. The shelf showed 95.5 g and a 24.5 g shopping deficit; reopening read exactly 95.5. Restored the original 120 g afterwards. A browser reload also retained the edited stock. |
| Explicit dinner replacement | Swap today's dinner proposed Tuna veggie melts with black beans, one serving, replacing Tomato egg rice with chicken. The proposal passed checks and remained unsaved until Confirm & save. |
| Replacement persistence | After confirmation and browser reload, Today showed the new dinner, 798 kcal / 53 g protein. Day total: 2,302 kcal / 159 g, against the unchanged rest-day target of 2,000–2,600 kcal / at least 100 g. |
| Weekly generation | December 14–20 returned 7 of 7 days on target. The UI was still loading at 23.3 s and the result was observed at 48.0 s, so completion lies within that observation interval; 48 s is an upper bound, not a precise server latency. |
| Weekly targets | Training remained 2,300–2,900 kcal / at least 110 g protein; rest remained 2,000–2,600 / at least 100 g. Daily displayed totals were 2,599/155, 2,298/159, 2,605/114, 2,302/124, 2,476/136, 2,466/138 and 2,131/105 (kcal/g). |
| Weekly persistence | Confirmed and saved the generated week; reloaded the browser, navigated to next week and verified saved status and 7/7 on target. |

The hosted tests used the Demo workspace. The replacement dinner and generated next week were retained there. UI observations do not independently identify whether GLM selection or the validated fallback produced the chosen week. A separate pre-deployment visit encountered Render's cold-start page; that wait is excluded from the generation observation above.

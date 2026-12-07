# Verification record

## Photo recognition recovery — 2026-12-07

- Added one bounded automatic retry for transient vision throttling, a shared vision-client cooldown, categorized errors and safe request-correlated logs. The mobile UI retains the prepared photo for explicit retry, prevents duplicate requests and offers manual entry or discard.
- Full regression: **242 Python tests and 25 Node tests passed**, with the existing Starlette/AnyIO deprecation warning. JavaScript syntax and Git whitespace checks passed. Independent review found no blocking or important issues.
- Backend tests cover transient retry/exhaustion/recovery, Retry-After, cooldown across requests, nontransient failures, safe logs and unchanged inventory after failure. Frontend tests cover retained-photo retry, countdown enforcement, manual fallback and duplicate upload prevention.
- In an isolated localhost browser fixture, recognition first returned a simulated 429 and then a simulated Egg candidate after explicit retry. Save was disabled until a quantity was entered. Confirming 2 eggs returned a successful inventory update; Kitchen displayed 2 eggs after a page refresh. The fixture uses a separate database and no API key.
- These checks verify recovery, confirmation and persistence plumbing, not real-model ingredient accuracy or provider availability. Live GLM vision can still be throttled. Deployment verification is recorded separately after publication.

## Direct chat actions — 2026-12-07

- Added model-independent shortcuts for today's menu, today's dinner replacement and tomorrow's lunch replacement. Free-text messages still use GLM. All shortcuts retain authentication, version checks, recipe assessment and explicit approval before plan changes.
- Backend tests verify no model calls, timezone/date resolution, next-week missing plans, unsupported-input rejection, stale conversation conflicts, and availability while the shared model slot is busy. Frontend tests exercise the real API adapter, cooldown bypass, duplicate-click prevention, retry invalidation, free-text routing and editable-draft retention.
- Full regression: **235 Python tests and 22 Node tests passed**, with the existing Starlette/AnyIO deprecation warning. JavaScript syntax and Git whitespace checks passed. Independent review found no blocking or important issues.
- In an isolated browser fixture, free text received a simulated 429 while the direct summary and swap buttons returned 200 during the remaining cooldown. With no approved fixture plan, the swap correctly requested plan creation instead of inventing a meal. This fixture uses no API key.
- The preceding release `9d0b32a` was also verified live: at 16:19:38 and 16:19:44 America/New_York, GLM returned 429/1305; controlled waits of 5.65s and 10.06s were followed by `/api/chat` 200 at 16:20:11 and the rendered daily menu. This is one observed recovery, not an availability guarantee.

## Model rate-limit handling — 2026-12-07

- Reproduced a live `/api/chat` 503 at 16:05:09 America/New_York. The browser's original response reported `BigModel rate limit reached`; the old UI hid it behind a generic unavailable message. A summary and one intervening replacement request succeeded. This establishes intermittent throttling for the captured request, not the cause of every earlier 503.
- Added categorized errors, generated request references, safe provider-code logging, bounded backoff honoring Retry-After, and a shared text-provider cooldown. The mobile UI preserves concrete failure messages and offers a countdown-gated explicit retry of the original payload. No automatic paid-model fallback or saved-plan changes.
- Full regression: **228 Python tests and 18 Node tests passed**, with the existing Starlette/AnyIO deprecation warning. JS syntax and Git whitespace checks passed. Independent code review reported no blocking findings.
- A separate localhost:8003 fixture returned a simulated 429: the browser showed the error reference, disabled Send/Retry with a 15-second countdown, then enabled Retry and successfully displayed the summary response. The fixture uses an isolated database and no API key; it is not production model-reliability evidence.
- See [model reliability](docs/model-reliability.md) for the response contract and Render troubleshooting procedure. Hosted deployment verification is recorded separately after publication.

## English submission review — 2026-12-04

- Reorganized the README, quickstart, API contracts and data-review reports in English. Renamed eleven project documents and removed obsolete chat instructions and a private design-canvas link. Historical results remain dated, and AI-assisted development is acknowledged.
- Checked 35 project Markdown files, 101 relative links, Python comments/docstrings and frontend/configuration text. Original-language source records, stable identifiers, multilingual fixtures and historical experiment outputs are explicit exceptions. [Audit results](artifacts/english-submission-review-20261204.json).
- Checked English display for all 56 production recipe titles/instructions and 167 ingredient names. Original production records and source files are unchanged. The source verifier checked 635 file hashes and SQLite/JSONL consistency across 613 documents, including one quarantined template.
- Fresh regression: **213 Python tests passed** with one upstream Starlette/AnyIO deprecation warning; **15 Node tests passed**. The restricted Windows run stalled in TestClient and was stopped; the completed Python run used the same environment outside that restriction. No live GLM requests were made for this cleanup.
- Updated the source-verification report to distinguish 45 quantity-complete tagged records from **41 standalone planning options** after meal-policy checks. This is a reporting clarification, not a catalog expansion.
- Updated the optional share-package scripts to use English instructions, include configuration examples, nested documentation and the historical fixture required by regression tests, and report measured test counts instead of a fixed historical count. A fresh extracted package passed all **213 Python tests**, source consistency checks, ZIP integrity and manifest hashes. Provider credentials and private runtime state remain excluded. This used the existing Windows Python environment, not a clean dependency installation.

## Hosted Render demo — 2026-12-04

- [Live mobile app](https://pantry-pilot-demo.onrender.com/mobile), deployed from `feature/mobile-cloud-integration` at `b05cb8c`; Render reports Docker Free / Live. Public health returned status `ok` and 56 recipes.
- Anonymous mobile access redirected to login; team login, Today, Week and Kitchen worked. The initialized sample week displayed 7/7 days on target; this was not a fresh hosted GLM weekly-generation test.
- A real hosted GLM dinner replacement returned a proposal passing checks, with daily totals 2,368 kcal / 149 g protein against the unchanged 2,300–2,900 kcal / >=110 g target. It was left unapproved.
- Hosted photo recognition was not completed: computer-use tooling stopped at the file picker. Do not interpret this as a successful recognition or a confirmed app failure. [Exact hosted observations and remaining checks](docs/cloud-integration-verification.md#hosted-acceptance-checks--2026-12-04).
- This update changes documentation only; earlier automated test counts below refer to their original runs and were not rerun for these prose edits.

## Mobile integration and guarded cloud startup — 2026-12-04

- Integrated the latest teammate frontend `c621d7d` with the contained main/backend changes on `feature/mobile-cloud-integration`; all four remote branch snapshots were inventoried. [Branch comparison, changes and evidence](docs/cloud-integration-verification.md).
- **213 Python tests and 15 Node tests passed**. Docker build/start and real browser login, mobile routes, meal log/undo, English rendering, desktop library and logout passed. Display-only fixtures are identified separately from real backend interactions.
- Real GLM retry: weekly generation returned 21 meals and passed checks; chat replacement and explicit approval passed in temporary state. **Images still returned HTTP 429 rate limits**, so the combined live smoke remains failed; the initial failed attempt is retained.
- At this earlier local verification stage, the Render blueprint and instructions were ready but no service had been created. The subsequent hosted checks are recorded above. Provider key stays server-side; free hosting uses shared, ephemeral demo state. Original source facts and planning targets are unchanged.

## Search recovery and complete-meal expansion — 2026-12-04

- Final regression: **180 Python tests passed** (one upstream Starlette/AnyIO deprecation warning), **7 Node tests passed**. Git whitespace checks passed. New API tests run against a temporary DB, not the running app. Independent final review found a breakfast parent/variant family-count bypass; its complete-week regression failed before the fix and passes after consistent search/validator/evaluator changes.
- Kept all four screenshot targets unchanged. Budget $75, empty pantry, no exclusions: four targets × unrestricted/30-minute filter × shortlist/full catalog = **16/16 deterministic planning scenarios passed**, with independent arithmetic and practical-policy checks. Highest target remains 2300–2900 kcal / >=110g protein: actual seven-day range 2326.6–2548.8 kcal, minimum protein 113.8g, scenario purchase cost $58.50. [Report and evidence](docs/search-and-fitness-verification.md).
- The original catalog's 1800–2400/90g missed solutions are now recovered using bounded diversity backtracking. Deterministic repair expands beyond the 18-item model shortlist when needed, preserving hard filters and final approval checks. Failure remains a bounded-search result, not a proof of infeasibility.
- Added eight app-authored complete plates (three breakfasts/five mains), plus seven weighed ingredient identities from archived USDA SR Legacy. **56 production records / 41 standalone options / 167 ingredients**. Original portions and nutrient labels are preserved; additions, authored time allowances and cooked-food prerequisites are explicit. Promotion rebuild is byte-identical.
- Rest-to-training adjustment tests cover 1500–2000/75g to 2300–2900/110g with no meals logged and with breakfast already eaten. Joint replacement respects protected slots/days and the 12,000-combination limit. API integration uses a temporary DB and explicit model test double, including proposal approval and oversized-plate rejection.
- These are tool/data regression results, **not new live GLM reliability evidence**. No production container, saved plan, main branch or teammate frontend was replaced. Earlier reports below retain their historical counts and runtime observations.

## Internal candidate batch 2 — 2026-12-03

- Reviewed 23 existing candidate source files with matching SHA256. Eight meal options admitted; 15 blocked with explicit evidence gaps. Production: **48 records, 33 standalone options, 160 ingredient records**. Review history has 89 events for 87 distinct sources, not 89 new recipes. See [batch report](docs/recipe-review-batch2.md) and `data_import/cleaned/internal_batch2_review.csv`.
- Final regression: **112 Python tests passed** (one upstream Starlette/AnyIO deprecation warning), **3 Node tests passed**, JS syntax and Git whitespace checks passed. The full suite stalls at local TestClient in the restricted Windows sandbox; the reported run completed outside that sandbox. No model credentials printed or committed.
- Independent source review found missing apple/pineapple food-family exclusions and an omitted salad chilling requirement. Added a failing regression, fixed aliases and preserved the chilling step with unknown total time, then reran the full suite. Veggie skillet eggs also retain unknown total time because the source header contradicts its instructions.
- `artifacts/internal-batch2-verification.json`: live Docker catalog matches local data; all eight new records evaluated through real HTTP. Two preserved archived profiles pass deterministic weekly repair, independent arithmetic and practicality checks, using new recipes. Scenario purchase costs $48.91 and $41.22. These are **not fresh GLM outputs**, actual store prices or a held-out success-rate study. Zero-budget approval returns 422; saved plan unchanged.
- Under default daily energy targets, <=30-minute coverage rises from 3 to 6 breakfasts and from 6 to 10 choices in each main-meal slot. Milk-excluded quick breakfasts rise from 0 to 1, still insufficient for a seven-day week with the four-repeat cap. Chinese egg/rice variants share a family cap; additional variants are not independent culinary variety. Cooked-rice/turkey dependencies and authored assembly estimates remain visible.

Reproduce: `python -m data_import.promote_internal_batch2`, rebuild the app, then `python scripts/check_internal_batch2.py`. Raw archives are preserved; source facts and decisions are separate from production admission.

## Quick meal expansion and exact failed-profile retest — 2026-12-03

- Added **five <=30-minute lunch/dinner options**, including tomato-egg rice and chicken-broccoli rice, and one quick breakfast burrito variant. Runtime catalog: **40 records / 25 standalone choices / 66 source reviews**. Original 60 reviews are unchanged. Chinese recipe sources are English-language primary authors; these are Chinese-style dishes, not claimed Chinese-language source records.
- Reviewed quantities, units, source yields, selected alternatives, source times and cooking steps against six original HTML files and hashes. Published labels remain estimates. Tomato-egg macros were recomputed from archived USDA SR Legacy records; chicken-broccoli combines its source label with USDA cooked rice. Rice is explicitly already cooked; 15/30-minute totals include an authored five-minute reheating/assembly allowance. No home-kitchen timing validation was performed.
- **Exact prior failed profile preserved:** $60, 1800–2400 kcal/day, protein >=80 g/day, max 30 minutes, peanut exclusion, Chinese preference and four pantry eggs. Live GLM evidence `artifacts/practical-meals-20261203T223655Z.json`: HTTP 200, `ready_for_review`, 32.09 seconds, one model planning attempt plus deterministic repair (10 recipe replacements / 11 meal edits). Seven recipes, max four occurrences, zero practical violations, 7/7 calorie and protein days, scenario purchase cost **$48.74**. Daily kcal 1800.937–1844.437; protein 81.038–106.725 g. Both new Chinese dishes were selected (four chicken-broccoli and three tomato-egg meals). Five of the six new choices appear in this draft; stuffed potatoes are available but were not selected.
- Two preceding provider HTTP 503 rate-limit outcomes remain in `artifacts/practical-meals-20261203T223129Z.json` and `artifacts/practical-meals-20261203T223441Z.json`. The later success does not establish service reliability or a held-out success rate. No model substitution was used.
- Separate deterministic HTTP evidence `artifacts/quick-catalog-http-20261203T223726Z.json` uses an archived GLM draft, not a fresh model call: repaired plan passes independent arithmetic/practical checks at $48.12; zero-budget approval returns 422. Both tests preserve saved-plan state. Four pantry eggs are deducted once; purchases remain proportional quantities, not rounded package checkout totals.
- Final regression: **106 Python tests passed**, one upstream deprecation warning; **3 Node tests passed**, JS syntax passed. Fresh review exposed missing mustard/chicken/tomato ingredient-family aliases and hidden time explanations; both fixed. Actual browser inspection confirmed 25 choices, new dropdown options, scaled ingredient quantities and time assumptions in both the recipe library and meal details, with no captured console errors. Final Docker image rebuilt with these fixes.

Reproduce with `python data_import/promote_quick.py`, `python scripts/check_quick_catalog.py` and `python scripts/check_practical_meals.py --case changed_requirements`. The first HTTP script is deterministic and the second makes real GLM requests. Source choices and exclusions: [Quick-meal review](docs/quick-meal-review.md).

## Practical meal portions and repetition — 2026-12-03

- Final fresh regression: **100 Python tests passed**, one upstream Starlette/AnyIO deprecation warning; **3 Node tests passed** and JavaScript syntax passed. Coverage includes realistic portion limits, recipe-family repetition, bounded repair, manual edits, independent metrics and rechecking historical saved plans without rewriting them. The rebuilt container returned HTTP 200 for health, the webpage and its 34-record catalog, including policy `meal-prep-v1`.
- New app-authored policy: four occurrences per recipe/week, at most two consecutive days in the same slot, no same-day recipe/family duplication, reviewed source-portion ranges and per-meal energy distribution. Four former options remain references, leaving **19 standalone choices / 34 records**. Source ingredient quantities and nutritional labels were not changed.
- Actual GLM comparison: `artifacts/practical-meals-20261203T220729Z.json` preserves every first-run outcome, including initial HTTP 503. Retrying only that case produced `artifacts/practical-meals-20261203T221411Z.json`: HTTP 200, `ready_for_review`, **9 unique recipes**, maximum **4** occurrences, **7/7 days** meeting calorie/protein targets, scenario cost **$59.86**, 47.75 seconds. The historical paired draft had two recipes, one repeated 14 times, and a meal with 687.5 g cooked rice and 5.5 hard-boiled eggs. The new draft's maxima are 250 g and 2 eggs. These ingredient numbers describe these meals, not universal dietary limits.
- The unchanged 30-minute modification case returns `needs_changes`: the current filtered catalog and bounded search did not produce a compliant week. An explicitly separate control retaining the other modified requirements but removing the time limit passes: 9 recipes, max 4 occurrences, 7/7 calorie/protein days and $59.57 scenario cost in 10.55 seconds. The control is not a successful result for the original 30-minute request.
- Zero budget and empty pantry remain `needs_changes`. Oversized manual edits fail verification and approval returns HTTP 422. Existing saved-plan state was unchanged in both live runs. Recipe/portion repairs are deterministic tool contributions recorded separately from GLM output.
- Browser inspection verified source-portion labels, reference-only recipe labels, expanded ingredient quantities and disabled approval for a failing manual draft; no captured console errors. The final app container was rebuilt after code simplification.
- **Limits:** synthetic development cases, not held-out effectiveness or taste testing. A constrained search failure is not proof of infeasibility. Short-cooking-time coverage needs expansion; hosted rate limits persist. Rules are product defaults, not medical validation. All costs remain proportional classroom scenario estimates.

Policy explanation: [Meal-quality verification](docs/meal-quality-verification.md). Reproduce all real API cases with `python scripts/check_practical_meals.py`, or retry one using `--case initial`.

## GLM text migration and local Qwen removal — 2026-12-03

- Default text provider: **GLM-4.7-Flash through BigModel**. Photo recognition remains **GLM-4.6V-Flash**, using the same server-side standard API key. No local model is required for normal startup.
- Final automated checks: **88 Python tests passed**, one upstream Starlette/AnyIO deprecation warning; **3 Node confirmation tests passed**; JavaScript syntax check passed. A review finding concerning malformed provider choices was fixed and covered by regression tests.
- Real HTTP/API evidence: `artifacts/glm-text-smoke-20261203T214102Z.json`. Chinese request extraction succeeded in 4.47s. Initial seven-day planning passed independent numerical checks in 20.48s (one planning attempt, scenario purchase cost $37.54). A changed profile with $60 budget, peanut exclusion, a 30-minute cooking limit and four pantry eggs passed in 23.94s (two planning attempts, scenario purchase cost $56.51). Both returned 21 meals and met the configured daily calorie/protein checks.
- The zero-budget, empty-pantry case stopped after three planning attempts and returned `needs_changes`, preserving the budget violation. A manual portion edit was recalculated and correctly failed the updated checks. Saved-plan state remained unchanged throughout the smoke test; generated drafts were not approved automatically.
- Earlier failures are retained in the other timestamped GLM smoke files. GLM-4.6V-Flash text requests encountered provider busy errors; GLM-4.7-Flash is now the fixed text model. Only recognized transient rate/busy errors receive bounded retries (at most three HTTP requests per model call). There is no automatic paid-model or Qwen fallback.
- The final app container was rebuilt. Browser inspection confirmed the GLM configuration indicator and cloud-data disclosure, with no captured console errors. Configuration status does not claim that a future API request will succeed.
- Removed the project's local Qwen GGUF weights, native llama runtime and runtime archive (1,264,406,344 bytes total, about 1.26 GB), plus its Compose model container and unreferenced pinned Docker model image. Qwen adapter code and historical evaluation artifacts remain for comparison; running it again requires downloading the model/runtime again. Normal startup does not do that automatically.
- **Limits:** these are development smoke cases, not a held-out success-rate study. Repeated meals and excessive portions remain possible despite passing numerical constraints. Costs use authored scenario prices. Hosted availability and latency vary; manual planning remains available when the API fails.

## Photo-assisted pantry input — 2026-12-03

- Full Python suite: **72 passed** (one existing Starlette/AnyIO deprecation warning). Node confirmation tests: **3 passed**. The provider adapter, malformed uploads, sanitized upstream errors, image metadata removal, draft-only suggestions and unchanged saved plans have automated coverage.
- Docker image rebuilt successfully with Pillow; the updated app is running at localhost:8000. The live page displays the missing-key setup message and still exposes manual pantry tools.
- Actual browser interaction on an isolated localhost:8002 server with **simulated provider results** verified file selection/preview, candidate review, missing-quantity rejection, applying egg total 4, clearing quantity after changing the ingredient/unit, and discard preserving total 4. No browser console errors were observed in this flow. No production inventory was modified by this fixture.
- Source review found no actionable issues. The reviewer's separate Python invocation stalled; the full passing suite above was run by the implementer.
- Subsequent real API smoke test: after configuring the key and recreating the app container, two public Fruits-360 photos were submitted through the actual `/api/pantry/recognize` endpoint. Both returned HTTP 200 from GLM-4.6V-Flash: banana in 5.34 seconds mapped to `banana`; tomato in 6.83 seconds was named `tomato_large` but remained unmatched (`ingredient_id: null`). User confirmation remained required and no quantities were inferred. Evidence: `artifacts/vision-live-smoke-2026-12-03.json`, including source links. These are two simple isolated-object images, not an accuracy benchmark or a cluttered-kitchen evaluation.
- **Not yet verified:** real-world ingredient accuracy across a held-out image set or mobile layout for the new review table. Photos do not estimate weights or create new catalog ingredients. Text planning was subsequently migrated to GLM as documented above.

Setup and limitations: [Photo-assisted entry](docs/photo-recognition.md).

## Recipe promotion update

Current recipe promotion: **58 tests passed**, real browser regression and Docker HTTP checks passed. Production contains **34 records / 23 selectable meal options**. All 60 prioritized sources have explicit decisions; 19 source recipes were accepted and 5 app-authored meal combinations added. Of the 60 sources, 15 participate in planning, 4 remain components, 41 remain blocked for documented reasons. See `docs/recipe-review-batch1.md`.

The real HTTP integration fixture uses new English and Chinese meals, passes default calorie/protein/budget targets, deducts 300g pantry cauliflower, and recalculates groceries after a meal replacement. Evidence: `artifacts/promoted-http-check.json`. This hand-selected fixture is not an AI output or a model success-rate claim.

The separate real Qwen2.5-1.5B Docker smoke case selected the two new Chinese meal combinations: one model call, 122.7s including deterministic repair, 14 initial violations corrected by changing portions of all 21 meals, final numerical checks passed, scenario cost $43.66. Evidence: `artifacts/promoted-ai-check.json`. Repetition is high and legacy smoothie/soup recipes remain in the output; this single development case demonstrates integration, not reliable or balanced product recommendations.

USDA SR Legacy is now used for three Chinese-language recipe variants and meal add-ons; source per-serving labels remain the basis for MedlinePlus recipes. Prices remain authored classroom scenarios. Canonical food-family exclusions apply across aliases; inventory is still specific to each preparation/unit row.

## Historical initial MVP evidence (nine eligible recipes)

The sections below describe the earlier catalog and experiment, not a current expanded-catalog success rate.

This is a working local engineering MVP with limited automatic planning quality. It is not a finished commercial product or the complete course submission.

## Verified implementation

- Final fresh suite: **37 passed**, one upstream Starlette/AnyIO deprecation warning. See `artifacts/final-verification.log`.
- Actual Chromium: 21 editable slots; invalid edits invalidate approval; negative pantry amounts blocked; check/save workflow; mobile overflow and JavaScript-error checks. See `artifacts/browser-check.json` and local screenshots. The browser fixture is a manually constructed plan, not an AI result.
- Docker app rebuilt from final application code; FastAPI health, catalog, API docs and empty-plan rejection queried over HTTP. CPU model service returned budget 60, maximum cooking time 30 and peanut exclusion from a real request. See `artifacts/docker-verification.json`.
- Real local Qwen2.5-1.5B-Instruct Q4_K_M inference; no paid API or scripted substitute for these model experiments. Local evaluation used the NVIDIA Vulkan backend; Docker smoke inference used CPU. Exact numerical reproducibility across backends is not guaranteed.
- Independent code review found four issues (stale approval, disabled input validation, missing allergen metadata, revision-outage evidence); fixes have regression coverage.

## Real model development results

Six synthetic profiles were used to diagnose and improve the implementation. They are **not held out**, include one intentionally infeasible zero-budget profile, and do not estimate population-level accuracy.

| Mode | Plans passing all checks | Interpretation |
|---|---:|---|
| One model response | 0/6 | Valid-looking JSON does not imply valid meal planning. |
| Same response, verified | 0/6 | Verification exposes problems; it does not change the plan. |
| Same response + numerical portion tool | 1/6 | Portion adjustment improved daily target compliance. |
| Portion tool + bounded model revisions | 1/6 | No additional success was demonstrated by LLM revision. |

The portion-tool and full-agent modes each met calorie and protein checks on 26/42 days. Those are target checks against source nutrition labels, not a health assessment. One full-agent revision ended at the model token limit; it remains in the denominator and its earlier draft/error remain logged.

| Full-agent profile | Passes all checks | Scenario purchase cost | Main remaining issue |
|---|---|---:|---|
| standard | No | $76.59 | Over $75 budget |
| budget | No | $69.88 | Over $35 budget |
| quick | Yes | $32.22 | No failed hard checks; variety/palatability not validated |
| no_peanut | No | $19.11 | Calorie/protein shortfall |
| zero_budget | No | $19.11 | Intentionally infeasible budget; also nutrient shortfall |
| uncovered_cuisine | No | $44.79 | Some daily shortfalls; revision token limit; unsupported cuisine |

Evidence: `artifacts/evaluation.json` preserves the initial experiment before the portion tool. `artifacts/evaluation-with-tools.json` reuses the genuine initial drafts and records new real revision calls. The initial failures informed the tool, so improvement is a development observation. The evaluator separately implements arithmetic but uses the same source labels; this is not independent nutritional validation.

## Data boundary

10 curated MedlinePlus/Food Hero records, **9 eligible for computed plans**. French toast is reference-only because pan grease lacks a quantity. 62 canonical ingredient identities. Source quantities, yields and units are retained; four source recipes were independently spot-checked during implementation.

**All default prices are authored classroom scenarios**, not downloaded retail prices. Nutrition comes from published recipe-serving labels, not a completed USDA ingredient match. Grocery costs are proportional quantities after pantry subtraction, not full-package checkout costs. No image recognition, fine-tuning, LangGraph or FAISS is implemented.

## Reproduce and continue

`scripts/verify.ps1 -SkipModelEvaluation` reruns tests, browser checks and Docker smoke tests. Omit the switch to also run a new real model study. New studies use timestamped filenames by default, preserving the original experiment; `--output` deliberately selects another path.

The successful development profile used budget 80, calorie range 1600–2200, minimum protein 60, maximum recipe time 30 minutes, empty pantry and scenario prices. These are test inputs, not dietary advice. A fresh request may differ from the recorded run. Inspect and approve results in the UI; a failed plan cannot be saved as approved.

Next priorities: expand computable everyday recipes, add verified prices, establish feasible reference plans, compare stronger free models and deterministic recipe selection, then freeze a separate evaluation set. GitHub publication, final report and presentation have not been completed by this MVP work.

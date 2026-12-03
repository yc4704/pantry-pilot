# Verification record

## Photo-assisted pantry input — 2026-12-03

- Full Python suite: **72 passed** (one existing Starlette/AnyIO deprecation warning). Node confirmation tests: **3 passed**. The provider adapter, malformed uploads, sanitized upstream errors, image metadata removal, draft-only suggestions and unchanged saved plans have automated coverage.
- Docker image rebuilt successfully with Pillow; the updated app is running at localhost:8000. The live page displays the missing-key setup message and still exposes manual pantry tools.
- Actual browser interaction on an isolated localhost:8002 server with **simulated provider results** verified file selection/preview, candidate review, missing-quantity rejection, applying egg total 4, clearing quantity after changing the ingredient/unit, and discard preserving total 4. No browser console errors were observed in this flow. No production inventory was modified by this fixture.
- Source review found no actionable issues. The reviewer's separate Python invocation stalled; the full passing suite above was run by the implementer.
- **Not yet verified:** a real BigModel request, real-photo ingredient accuracy, or mobile layout for the new review table. The key was not configured during these checks. Mocked responses prove integration behavior, not model accuracy. Photos do not estimate weights or create new catalog ingredients.

Setup and limitations: [智谱拍照录入配置](docs/智谱拍照录入配置.md).

## Recipe promotion update

Current recipe promotion: **58 tests passed**, real browser regression and Docker HTTP checks passed. Production contains **34 records / 23 selectable meal options**. All 60 prioritized sources have explicit decisions; 19 source recipes were accepted and 5 app-authored meal combinations added. Of the 60 sources, 15 participate in planning, 4 remain components, 41 remain blocked for documented reasons. See `docs/60条菜谱复核与接入结果.md`.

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

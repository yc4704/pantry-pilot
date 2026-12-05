# PantryPilot

**Plan a week of meals using recipes you can trace, ingredients you already have, and calculations you can inspect.**

[中文组内交接](docs/组内交接说明_2026-12-03.md) · [Data review](docs/60条菜谱复核与接入结果.md) · [Verification](VERIFICATION.md) · [Contributing](CONTRIBUTING.md)

The combined app is on **`feature/mobile-cloud-integration`**, based on the teammate's latest `feature/mobile-frontend`. It includes both `/mobile` and the original desktop page `/`, with the existing backend and recipe data. See the [branch integration summary](docs/cloud-integration-verification.md), [mobile guide](docs/mobile-frontend.md), and [Render deployment instructions](docs/render-deployment.md). Chat provides bounded plan summaries and reviewed single-meal proposals; it never approves changes automatically.

A meal-planning web app with GLM cloud API assistance, available as a hosted team demo or a local installation. Users confirm targets, ingredient exclusions, pantry quantities and a weekly budget. The assistant retrieves source-linked recipes, proposes a weekly menu and revises it using deterministic tool feedback. Manual planning and arithmetic also work without an LLM.

## Open the hosted team demo

**[Open PantryPilot](https://pantry-pilot-demo.onrender.com/mobile)** — enter the team passcode shared privately by the project owner. Teammates using this link do not need to clone the repository, install Docker or supply a GLM API key. The desktop interface is available at the same site's `/` route.

The live service deploys **`feature/mobile-cloud-integration`**, not `main`. Use this branch for integration work; a future merge into `main` must also be reflected in the deployment configuration. Do not commit the team passcode, provider key or `.env`.

This is one shared demo workspace: meal plans, pantry and logs are shared. Free hosting can sleep when idle and lose local state after sleep, restart or redeploy; startup recreates a sample week only in an empty workspace. It does not recover previous user records.

**Hosted checks on December 4, 2026:** login, Today, Week and Kitchen loaded; the saved sample week displayed 7/7 days on target; a real GLM dinner-replacement proposal passed checks and was left unapproved. Hosted photo recognition remains unverified. See the [live acceptance record](docs/cloud-integration-verification.md#hosted-acceptance-checks--2026-12-04) for exact scope and pending checks.

**Current evidence:** See `VERIFICATION.md` for the latest real GLM text/vision smoke checks and regression results. Two isolated-object photos have been tested; real kitchen-photo accuracy remains unmeasured. Prices are classroom scenarios. The older nine-recipe development study passed 1/6 profiles; this is historical evidence, not the expanded catalog's success rate. Read `VERIFICATION.md` before interpreting this as a reliable planning product.

**Production catalog:** 41 standalone planning options within 56 production records, with 167 ingredient records. The latest addition contains three breakfasts and five main-meal combinations made from reviewed parent recipes and weighed USDA additions. These are app-authored complete meals, not eight newly published source recipes. They are loaded into planning and grocery arithmetic. Earlier source review retained 89 review events covering 87 distinct sources; the eight new composition records are documented separately. The 612-candidate archive is separate and must not be added to production counts. See [search fixes, meal data and unchanged-target results](docs/search-and-fitness-verification.md). Cooked-food prerequisites are explicit, assembly times are estimates and prices remain classroom scenarios.

## Start with GLM API (default)

Both text and photo features use your **standard BigModel API key**. Text planning uses `glm-4.7-flash`; photo recognition uses `glm-4.6v-flash`. Both are officially listed free models, subject to provider availability and rate limits. There is no automatic paid or local-model fallback.

```sh
git clone https://github.com/yc4704/pantry-pilot.git
cd pantry-pilot
git switch feature/mobile-cloud-integration
```

Copy `.env.example` to `.env` **only if `.env` does not already exist**, set `ZHIPU_API_KEY`, then:

```sh
docker compose up --build -d app
```

Open **http://127.0.0.1:8000/mobile** (desktop: `/`, API docs: `/docs`). After changing the key, run `docker compose up -d --force-recreate app`. `.env` is excluded from Git and the image build context. Do not share it or print expanded Compose configuration. A configured key is not proof of valid authentication; actual actions check the connection.

Windows without Docker: run `.\setup.ps1`, configure `.env`, then `.\start.ps1`. The default no longer downloads or starts Qwen. Python 3.12+ is required. Manual tools work without a key. Local development is unauthenticated unless `DEMO_PASSCODE` is set; use the [guarded deployment configuration](docs/render-deployment.md) before exposing the service. `docker compose down` preserves approved plans in the named volume; do not use `down -v` unless you intend to erase them. Hosted team demos share one workspace, not individual accounts.

## Cloud data and photo confirmation

Text AI actions send the request, confirmed planning profile (including pantry/preferences) and candidate recipe summaries to BigModel. Photo actions send a resized, metadata-stripped image. The app does not persist photos. Manual arithmetic and inventory edits stay local. Internet access is required for both GLM models.

In **Pantry & prices**, choose a JPEG/PNG/WebP photo, request recognition, correct catalog matches and enter quantities. Confirmed quantities replace pantry totals in the draft, invalidate prior checks and feed subsequent planning. They never silently add guessed weights or change saved plans. See [中文配置说明](docs/智谱拍照录入配置.md).

## Optional Qwen comparison

The local Qwen adapter and historical evaluation files are retained. On this machine, the user requested removal of its downloaded weights/runtime and running service; re-download is required to run it again. Do not interpret old Qwen scores as current GLM results.

To reproduce a local-model comparison deliberately: run `python scripts/download_model.py`, set `MODEL_PROVIDER=local` in your shell, then `docker compose --profile ai up --build -d`. The optional model container runs CPU inference and needs ~1.12 GB of downloaded weights plus runtime memory. On Windows, `setup.ps1 -WithModel` can reinstall the optional native runtime; set `$env:MODEL_PROVIDER='local'` before `start.ps1`. The normal GLM startup does not start it.

## What the MVP does

- Structured targets: calorie range, minimum protein, weekly budget, cooking-time limit, ingredient exclusions and the nine named allergen groups.
- GLM can extract proposed preference fields; the user reviews them before applying. Free text and cuisine are soft preferences; the confirmed form controls hard checks.
- Source-linked recipe library, original quantities/units/yield, and published per-serving nutrition.
- 21 editable meal slots, adjustable serving multipliers, seven daily nutrition totals, aggregated ingredient demand, pantry subtraction once per week, estimated amount-to-buy costs.
- Meal-prep defaults allow a recipe up to four times weekly, no more than two consecutive days in the same slot, and different meal families within each day. Reviewed portion ranges and per-meal energy distribution prevent tiny meals and oversized portions from passing on daily totals alone. Expand a meal to see actual ingredient amounts; source portions are not a count of people.
- One initial model proposal plus at most two model revisions. Tools first adjust portions within reviewed quarter-serving ranges, then search bounded recipe/portion combinations if needed. Every model attempt and tool action is retained. Failure reports unmet constraints; it does not prove that no feasible plan exists or relax the user's targets.
- Explicit approval and SQLite persistence. Editing invalidates approval. A failed or stale proposal cannot overwrite a confirmed plan. Planning does not consume pantry stock.
- Export plan JSON and grocery CSV.

## What the data can and cannot support

Read `data/DATA_CARD.md`. The previously downloaded Food.com parquet is kept separately under `../data/foodcom`; it is **not** used for production arithmetic because ingredient units are missing and ingredient arrays are often misaligned.

The production catalog combines the original ten records with `data/reviewed_supplement.json`, `data/quick_supplement.json`, `data/internal_batch2.json` and `data/fitness_supplement.json`: 56 records, 41 standalone choices after applying reviewed portion policies. Those policies are authored product defaults, not clinical limits. French toast and component/reference-only records cannot pass standalone meal checks. MedlinePlus nutrition uses published per-serving labels; selected Chinese variants and weighed additions use documented USDA estimates. The latest reproducible builder is `python -m data_import.promote_fitness_meals`; its small reference extract is committed, so teammates do not need the large USDA archive. Recipe notes retain assumptions and cooked-food dependencies. Unresolved chilling/total-time requirements fail any time-limit filter. Evaluation checks arithmetic against these data, not biochemical accuracy.

Default ingredient prices are explicitly **classroom scenario assumptions**, not observed retail prices. Users can enter price quotes in canonical units. Budget means proportional ingredient amounts needed after pantry subtraction. It does not estimate package checkout totals, delivery, tax or promotions. Dry/cooked/canned states and different canonical units are kept separate. No universal cup-to-gram conversion is used.

Allergen tags are manual screening for the listed recipe ingredients, not a guarantee about brands, substitutions or cross-contact. Cuisine coverage and variety are limited. The system does not infer calorie targets from health/body data or provide medical meal plans. Photo recognition is assisted input, not weight estimation or food-safety assessment. CNN/LLM fine-tuning is out of scope.

## Technical architecture

```text
Structured form / reviewed extracted preferences
  -> filtered recipe retrieval (lexical preference ranking for this small library)
  -> GLM-4.7-Flash chooses recipe IDs and serving multipliers
  -> Python verifies coverage, nutrition, restrictions, time, net cost and meal quality
  -> reviewed portion search, then bounded recipe/portion repair; full weekly recheck
  -> bounded model revision using structured feedback
  -> human review -> SQLite approved plan
```

`app/core.py` contains model-free calculation tools; `app/quality.py` verifies practical defaults. `app/portions.py` searches portions per day, allocating a seventh of pantry stock per day for ranking. `app/practical.py` searches recipe and portion combinations with a bounded weekly beam, cumulative inventory demand and repetition limits. These are heuristics, not globally optimal solvers. The authoritative verifier deducts inventory once over the full week. `app/agent.py` is an explicit bounded Python state machine. **This implementation does not use LangGraph or FAISS**; do not claim those in the final report.

`app/model.py` defaults to the BigModel chat-completions API, with a JSON-schema instruction, temperature 0 and thinking disabled. This is prompt-based schema guidance, not guaranteed constrained decoding; all outputs are parsed and validated in Python. The explicit `MODEL_PROVIDER=local` option retains the llama.cpp adapter with seed 5560. Errors remain visible; failed revisions preserve the prior draft and error trace. There is no hidden model substitute.

## API examples

`GET /health`, `GET /api/catalog`, `GET /api/model-status`, `GET /api/plans/latest`.

```json
POST /api/proposals
{
  "profile": {
    "budget": 75,
    "kcal_min": 1800,
    "kcal_max": 2400,
    "protein_min": 80,
    "allergens": ["peanut"],
    "preferences": "Use pantry ingredients first. Prefer savory breakfasts.",
    "pantry": [],
    "prices": {}
  },
  "mode": "agent"
}
```

Use ingredient IDs and units from `/api/catalog`. The response is a draft, not a saved plan. POST `{"confirm":true}` to `/api/proposals/{id}/approve` only after all checks pass. `/api/proposals/manual` takes the same profile and a `meals` array. `/api/assess` checks without persisting. `/api/interpret` takes `{"text":"..."}` and returns suggested fields for review. See `/docs` for complete schemas.

## Tests and evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run
```

New evaluation runs use timestamped output filenames; `--output PATH` overrides that destination. `scripts/verify.ps1 -SkipModelEvaluation` reruns the engineering checks without repeating the model experiment.

The evaluation uses **six synthetic development profiles**, not a held-out user study. It includes an intentionally infeasible zero-budget case. Four modes share the same genuine model-generated initial plan: one-shot, verification without revision, numerical portion repair without additional model calls, and the full agent. One-shot and verify-only have identical plan quality by design; checks add visibility. The tools-only baseline separates numerical improvements from further LLM revision. The evaluator independently recomputes quantities and metrics without importing production calculation helpers. Failed calls remain in denominators. Logs retain actual responses, timing, seed, model and catalog hash.

`artifacts/evaluation.json` preserves the initial three-mode experiment before the portion tool existed. That failed development experiment motivated the tool. `python -m evaluation.replay` reuses those genuine first drafts but makes new real model calls for revisions; it writes `artifacts/evaluation-with-tools.json`. It requires an unchanged catalog hash. Because these profiles informed the implementation, neither file should be described as an unbiased held-out benchmark.

For a final report, expand the test profiles, freeze them before tuning, repeat runs, distinguish feasible from infeasible cases, and disclose small-library and scenario-price limits. Do not interpret unit-test success as LLM success, nor any smoke-study result as general user effectiveness.

Browser regression uses a separate test database/server on port 8002 and `scripts/browser_check.py`. Its screenshots use a manually constructed source-grounded fixture, not a claim about AI planning quality.

## Files

The earlier data/product audit is in `docs/数据与功能优先项审计.md`, with a proposed meal contract and 23 acceptance definitions. Historical evidence is under `research/data_foundation/`; it does not certify meal quality. The subsequent production expansion is recorded in `docs/60条菜谱复核与接入结果.md`. Team startup and handoff instructions are in `docs/组内交接说明_2026-12-03.md`.

- `app/`: API, calculations, model adapter, agent, SQLite storage.
- `static/`: editable browser interface.
- `data/`: curated records, sources and data card.
- `tests/`: deterministic unit and API tests.
- `evaluation/`: independent scorer, synthetic profiles, real-model comparison runner.
- `artifacts/`: generated test/evaluation evidence; see `VERIFICATION.md` for actual run status.
- `docs/`: design, implementation plan and progress decisions.

## Sources and licenses

- GLM text: https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash
- GLM vision: https://docs.bigmodel.cn/cn/guide/models/free/glm-4.6v-flash
- Historical Qwen comparison: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF (Apache-2.0).
- Model runtime: https://github.com/ggml-org/llama.cpp (MIT; portable build b12935 used locally).
- FastAPI deployment reference: https://fastapi.tiangolo.com/deployment/docker/.
- Recipe source URLs and attribution appear per record and in the data card. Repository code license does not override third-party data/model licenses.

This repository publishes the implementation, reviewed data, source attribution and experimental evidence. Model binaries, virtual environments, personal saved plans and local runtime logs are excluded. Third-party data and model licenses remain separate; no project-wide open-source license has been selected yet.

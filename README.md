# PantryPilot

**Plan a week of meals using recipes you can trace, ingredients you already have, and calculations you can inspect.**

[中文组内交接](docs/组内交接说明_2026-12-03.md) · [Data review](docs/60条菜谱复核与接入结果.md) · [Verification](VERIFICATION.md) · [Contributing](CONTRIBUTING.md)

A local meal-planning web app with an open-weight AI assistant. Users confirm targets, ingredient exclusions, pantry quantities and a weekly budget. The assistant retrieves source-linked recipes, proposes a weekly menu and revises it using deterministic tool feedback. Manual planning and arithmetic also work without an LLM.

**Current evidence:** 72 Python tests and 3 photo-confirmation JavaScript tests pass. Photo-provider tests use simulated responses; real recognition quality awaits an API key and an image evaluation set. Prices are classroom scenarios. The older nine-recipe development study passed 1/6 profiles; this is historical evidence, not the expanded catalog's success rate. Read `VERIFICATION.md` before interpreting this as a reliable planning product.

**Production catalog:** 23 selectable meal options (previously 9), within 34 production records including components/reference recipes. All 40 English + 20 Chinese-language prioritized sources were reviewed: 19 source recipes accepted, 5 explicit meal combinations built; 15 source recipes participate in planning directly or through combinations, 4 remain component-only, 41 have specific unresolved blockers. The full 612-record import remains a source archive, not the production catalog. Read `docs/60条菜谱复核与接入结果.md` and `data_import/cleaned/reviewed_60.csv`.

## Start on this Windows machine

**Cloning this repository on another computer?** Use the portable Docker steps below. Model weights, virtual environments, the Windows GPU runtime, and personal saved plans are intentionally excluded from Git.

```sh
git clone https://github.com/yc4704/pantry-pilot.git
cd pantry-pilot
docker compose up --build -d app
```

Open `http://127.0.0.1:8000` for manual planning. To enable local AI, use Python 3.12+ (`python3` on many Mac/Linux systems):

```sh
python scripts/download_model.py
docker compose --profile ai up --build -d
```

The model download is approximately 1.12 GB and is SHA256-checked. Docker runs inference on CPU by default. This repository is code and data; it is not a hosted public web app. Never expose the unauthenticated single-user service directly to the internet.

The project has its own `.venv`, downloaded model in `models/`, and portable runtime in `.runtime/`. From this directory:

```powershell
$env:LLAMA_DEVICE = 'Vulkan1' # verified RTX 4060 on this machine only
.\start.ps1
```

Open **http://127.0.0.1:8000**. Interactive API docs: **http://127.0.0.1:8000/docs**.
The service is for a single local user. Do not expose the unauthenticated app to the internet.
The model starts in the background. Its logs are `artifacts/model.stderr.log`. Check `http://127.0.0.1:8081/health` if the UI says offline.
On another Windows machine, inspect `.runtime/llama/llama-server.exe --list-devices` before setting `LLAMA_DEVICE`; omit the variable for automatic selection.

## Fresh installation

Use Python 3.12 or newer. PowerShell:

```powershell
.\setup.ps1 -WithModel
.\start.ps1
```

`setup.ps1` creates a project-only virtual environment and downloads the official Qwen model (~1.12 GB), checking its SHA256. The model is Qwen2.5-1.5B-Instruct Q4_K_M, Apache-2.0. No API key or paid service is required. Open weights do not remove local hardware and electricity costs. For CPU inference, Docker below avoids the Windows Vulkan runtime requirement.

## Docker — course submission path

After the model download:

```sh
docker compose --profile ai up --build -d
curl http://localhost:8000/health
curl http://localhost:8000/api/model-status
```

The app and model run in separate containers. The model container uses CPU by default, so it does not require an NVIDIA GPU. Initial image/model downloads need internet. After download, inference and application use local files. Allow adequate RAM; the quantized model alone is ~1.12 GB, with additional context/runtime and Docker memory overhead. CPU latency varies; requests time out after 300 seconds.

For manual-only mode, `docker compose up --build -d` starts the app without a model. The UI explicitly reports the assistant offline. This is a diagnostic/manual mode, not a replacement for the Generative AI requirement.

`docker compose down` stops the containers and preserves the named volume with approved plans. Do not use `down -v` unless you intend to erase saved plans. Model weights are not included in the app image or Git repository.

If port 8000 is already occupied by `start.ps1`, stop that app before starting Compose, or change the host-side port in compose.yaml.

## Optional photo-assisted pantry entry

The **Pantry & prices** tab accepts a JPEG, PNG or WebP photo. BigModel's `glm-4.6v-flash` suggests ingredient names and catalog matches; the user corrects matches and supplies quantities before applying them. Confirmed amounts replace pantry totals in the current draft, invalidate old checks and feed the existing meal planner. Photos never automatically change saved plans.

Copy `.env.example` to `.env` only if `.env` does not already exist, then set `ZHIPU_API_KEY` to a **standard BigModel API** key. Never commit or share it. For Docker, run `docker compose up -d --force-recreate app` after changing the key. The optional photo service sends the normalized image to BigModel; manual tools and local meal planning do not require this key. See [中文配置与使用说明](docs/智谱拍照录入配置.md). Model availability and account limits are controlled by the provider; there is no automatic paid fallback.

## What the MVP does

- Structured targets: calorie range, minimum protein, weekly budget, cooking-time limit, ingredient exclusions and the nine named allergen groups.
- Local model can extract proposed preference fields; the user reviews them before applying. Free text and cuisine are soft preferences; the confirmed form controls hard checks.
- Source-linked recipe library, original quantities/units/yield, and published per-serving nutrition.
- 21 editable meal slots, adjustable serving multipliers, seven daily nutrition totals, aggregated ingredient demand, pantry subtraction once per week, estimated amount-to-buy costs.
- One initial model proposal plus at most two model revisions. A numerical tool searches quarter-serving multipliers (0.25–4) for the chosen recipes before asking the LLM to revise further. Every model attempt and tool action is retained. An infeasible plan is marked with unmet constraints; constraints never change themselves.
- Explicit approval and SQLite persistence. Editing invalidates approval. A failed or stale proposal cannot overwrite a confirmed plan. Planning does not consume pantry stock.
- Export plan JSON and grocery CSV.

## What the data can and cannot support

Read `data/DATA_CARD.md`. The previously downloaded Food.com parquet is kept separately under `../data/foodcom`; it is **not** used for production arithmetic because ingredient units are missing and ingredient arrays are often misaligned.

The production catalog combines the original ten records with `data/reviewed_supplement.json`: 34 records, including 23 selectable meal options. French toast and component-only records are not standalone planning choices. MedlinePlus nutrition uses published per-serving labels; three Chinese-language source variants and rice/egg additions use documented USDA ingredient estimates. `data/DATA_CARD.md` describes the original ten-record base; `docs/60条菜谱复核与接入结果.md` describes the extension. Evaluation checks arithmetic against these data, not biochemical accuracy.

Default ingredient prices are explicitly **classroom scenario assumptions**, not observed retail prices. Users can enter price quotes in canonical units. Budget means proportional ingredient amounts needed after pantry subtraction. It does not estimate package checkout totals, delivery, tax or promotions. Dry/cooked/canned states and different canonical units are kept separate. No universal cup-to-gram conversion is used.

Allergen tags are manual screening for the listed recipe ingredients, not a guarantee about brands, substitutions or cross-contact. Cuisine coverage and variety are limited. The system does not infer calorie targets from health/body data or provide medical meal plans. Photo recognition is assisted input, not weight estimation or food-safety assessment. CNN/LLM fine-tuning is out of scope.

## Technical architecture

```text
Structured form / reviewed extracted preferences
  -> filtered recipe retrieval (lexical preference ranking for this small library)
  -> local Qwen model chooses recipe IDs and serving multipliers
  -> Python verifies recipe coverage, nutrition, restrictions, time and net cost
  -> numerical portion search within the same recipes; full weekly recheck
  -> bounded model revision using structured feedback
  -> human review -> SQLite approved plan
```

`app/core.py` contains model-free calculation tools. `app/portions.py` searches a bounded portion grid separately per day; it is a heuristic, not a globally optimal weekly diet solver. It allocates a seventh of pantry stock per day for ranking, then the authoritative verifier deducts actual pantry demand over the full week. `app/agent.py` is an explicit bounded Python state machine. **This implementation does not use LangGraph or FAISS**; do not claim those in the final report. These frameworks are optional future changes, not prerequisites to demonstrating the agent loop.

`app/model.py` calls the local llama.cpp OpenAI-compatible `/v1/chat/completions` endpoint with a JSON schema, temperature 0 and seed 5560. Schema-constrained decoding helps valid structure; it does not guarantee correct recipe choice or arithmetic. Model outputs are validated again in Python. Model failures return a visible error, never a hidden rule-generated substitute.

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

- Model: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF (Apache-2.0).
- Model runtime: https://github.com/ggml-org/llama.cpp (MIT; portable build b12935 used locally).
- FastAPI deployment reference: https://fastapi.tiangolo.com/deployment/docker/.
- Recipe source URLs and attribution appear per record and in the data card. Repository code license does not override third-party data/model licenses.

This repository publishes the implementation, reviewed data, source attribution and experimental evidence. Model binaries, virtual environments, personal saved plans and local runtime logs are excluded. Third-party data and model licenses remain separate; no project-wide open-source license has been selected yet.

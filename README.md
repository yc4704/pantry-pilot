# PantryPilot

Weekly planning searches the reviewed catalog first and validates all confirmed
targets before contacting GLM. The model selects among up to three verified
schedules; it cannot rewrite their recipes, portions, or targets. Selection uses
one request with a 25-second HTTP timeout. Model errors or invalid selections
return the verified base schedule with an explicit notice. Unresolved bounded
search returns an unapproved draft and never silently relaxes targets. The
`verify_only` mode retains model-first generation for evaluation comparisons.

A weekly meal planner for students who cook for themselves and want to balance fitness targets, a grocery budget and available ingredients.

[Final report](docs/submission/PantryPilot_Final_Report.docx) · [Live demo](https://pantry-pilot-demo.onrender.com/mobile) · [Quickstart](QUICKSTART.md) · [Verification](VERIFICATION.md) · [Data card](data/DATA_CARD.md) · [API contracts](docs/backend-workflows-api.md)

## Try the app

The hosted demo requires a passcode supplied privately by the project team. Users do not need their own model key or a local installation. The current submission is on **`main`**; the same application code is maintained on **`feature/v1`**, which Render tracks. Other development branches retain project history. The desktop interface is available at the same site's `/` route.

The app offers Demo data and My data modes. These are two server-side workspaces, not individual user accounts: visitors in the same mode share its profile, pantry, plans and logs. Free hosting can sleep and lose local state after a restart or redeployment. With demo seeding enabled, startup initializes the demo workspace; My data starts empty. Seeding does not restore previous user records. See [v1 deployment instructions](docs/deploy-render-v1.md).

## Features

- Plan seven days of breakfast, lunch and dinner from reviewed recipes, with user-confirmed nutrition targets, budget, exclusions, cooking time and cuisine preferences.
- Use Ask Avo to summarize a plan or propose a replacement. Weekly AI planning and revisions use GLM; deterministic tools calculate nutrition, ingredient quantities, estimated costs and constraint violations.
- Review changes before saving. Failed or outdated proposals cannot overwrite an approved plan.
- Log meal portions, undo logs, maintain pantry quantities and view the remaining week's grocery list.
- Record training or rest days and review adjustments to uneaten meals against the corresponding user-set targets.
- Upload an ingredient photo, correct catalog matches and confirm quantities before adding items to the pantry.
- Browse recipes, edit menus, check calculations and select verified swaps without calling a language model.

Meal-prep defaults allow a recipe or recipe family up to four times per week, no more than two consecutive days in one slot, and different meal families within each day. Each recipe has a reviewed serving range. Serving multipliers scale source quantities; they are not a count of people.

## Run locally

```sh
git clone https://github.com/yc4704/pantry-pilot.git
cd pantry-pilot
git switch feature/v1
```

Copy `.env.example` to `.env` if it does not already exist. Set `ZHIPU_API_KEY` to a standard BigModel API key, then run:

```sh
docker compose up --build -d app
```

Open [the mobile app](http://127.0.0.1:8000/mobile), [desktop app](http://127.0.0.1:8000/) or [API documentation](http://127.0.0.1:8000/docs). Manual tools work without a model key. Windows users can instead run `setup.ps1` and `start.ps1` with Python 3.12+. Full instructions, environment settings and the optional local Qwen comparison are in [QUICKSTART.md](QUICKSTART.md).

Keep keys and passcodes in environment variables. They are not included in Git, browser responses or the Docker build context. Text requests send confirmed planning context and candidate summaries to BigModel. Photo requests send a resized, metadata-stripped image; images are not persisted by the app.

## Architecture

```text
Web UI -> FastAPI -> confirmed profile and reviewed catalog
                  -> bounded search -> verified candidate schedules
                  -> GLM selects a candidate, or verified fallback
                  -> user review -> approved plan in SQLite
```

The frontend uses plain HTML, CSS and JavaScript. The default weekly workflow in `app/search_first.py` constructs and validates schedules before model selection. Chat, custom dishes and off-plan estimates have separate workflows with explicit confirmation before writes. The older model-first path is retained for comparisons, not used as the default weekly flow. Search limits are explicit; an unsuccessful search is not proof that no feasible plan exists.

Text defaults to `glm-4.7-flash`; set `GLM_TEXT_MODEL=glm-4.7-flashx` to opt into paid text requests. Image recognition stays on `glm-4.6v-flash`. See [text model configuration](docs/text-model-configuration.md) for setup and billing boundaries. Provider errors and rate limits are surfaced without an automatic paid-model fallback. Model output is parsed and validated in Python. This implementation uses neither LangGraph nor FAISS and does not fine-tune a CNN or LLM.

## Data

The production catalog contains **64 records, 49 standalone planning options and 184 ingredient records**. The separate archive contains **612 recipe candidates**; archive membership does not make a recipe eligible for planning.

Production records combine reviewed MedlinePlus recipes, selected Chinese recipe variants and explicitly authored meal combinations. Published nutrition labels or documented USDA estimates support calculations. The latest supplement adds eight plant-based plates with weighed ingredients and archived USDA references; these are authored combinations, not eight new published source recipes. See the [data pipeline](data_import/README.md) and [search and meal-expansion results](docs/search-and-fitness-verification.md).

Prices are classroom assumptions or user quotes, not observed supermarket prices. The budget estimate covers proportional ingredient quantities after pantry subtraction, not packaged checkout totals, tax or delivery. Food.com was audited but is not used for production arithmetic. USDA ERS/BLS price data are not integrated.

Project documentation and interface copy are English. Original Chinese recipe text, source paths, stable identifiers and multilingual test inputs are retained for traceability. The English display layer does not alter source quantities or nutrition.

## Evaluation

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --test tests/*.cjs
python -m data_import.verify_library
```

[VERIFICATION.md](VERIFICATION.md) records dated test runs, live model checks and their limits. The unchanged-target regression passed 16 deterministic planning scenarios, including a 2300–2900 kcal / at least 110 g protein target. These results measure the tools and catalog, not general LLM reliability.

Live checks have demonstrated weekly planning and replacement workflows, but provider rate limits have also caused failures. Photo smoke checks include an earlier hosted success and later rate-limited requests; no diverse human-labelled accuracy benchmark has been completed. Earlier experiments are development studies, not held-out user benchmarks. Unit-test counts, deterministic scenario results and live model outcomes are reported separately. The [combined evaluation record](docs/evaluation/PantryPilot-测评报告-v1-20261208.html) preserves versioned results, including failures and subsequent retests.

## Scope and limitations

The [December 8 effectiveness pilot](docs/evaluation-current-pilot-20261208.md) records 12 search scenarios and 36 real model calls. Run `python -m evaluation.run` to regenerate its summary without API calls; see the [evaluation protocol](docs/evaluation-protocol.md) for fresh runs. Successful fallback plans are reported separately from successful model selection.

This is a course-project prototype, not a medical nutrition service. Targets are user-confirmed; ingredient restrictions are catalog screening rather than a guarantee about brands or cross-contact. Cuisine and allergy coverage remain limited. Photo recognition does not estimate food weights. Real kitchen accuracy, cooking times, retail prices and user acceptance need further measurement.

AI tools assisted development and documentation. Model-generated suggestions are constrained by reviewed catalog data and checked by deterministic code; test evidence and remaining limitations are retained in the repository.

## Repository guide

| Location | Contents |
|---|---|
| `app/`, `static/` | Backend and desktop/mobile interfaces |
| `data/` | Production catalog, reference extracts and candidate database |
| `data_import/` | Source snapshots, cleaning, review and promotion rules |
| `tests/`, `evaluation/` | Regression tests and independent evaluation |
| `artifacts/` | Dated experimental evidence and verification records |
| `docs/` | API contracts, data-review reports and deployment guide |
| `research/data_foundation/` | Historical feasibility audit and design proposals |

See [CONTRIBUTING.md](CONTRIBUTING.md) for code and data contributions. Third-party sources retain their original attribution and license records.

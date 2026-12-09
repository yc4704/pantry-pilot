# Quickstart

Use `feature/v1` for the current application and Render deployment. The [hosted demo](https://pantry-pilot-demo.onrender.com/mobile) needs only the privately shared team passcode. Demo data and My data are two shared server workspaces, not separate accounts for each visitor.

## Docker

1. Clone the repository and run `git switch feature/v1`, as shown in [README.md](README.md).
2. Copy `.env.example` to `.env` only if `.env` does not already exist. Set `ZHIPU_API_KEY` for AI features.
3. Run `docker compose up --build -d app`.
4. Open `http://127.0.0.1:8000/mobile` or the desktop route `/`. API schemas are at `/docs`.

After changing environment settings, run `docker compose up -d --force-recreate app`. `docker compose down` preserves the state volume; `down -v` deletes it. Never share `.env` or expanded Compose output containing credentials.

## Windows without Docker

Use Python 3.12 or newer. Run `./setup.ps1`, configure `.env`, then run `./start.ps1`. The default startup uses GLM API access and does not download a local model. Manual editing and calculations remain available without a key.

## First workflow

For a runnable API example, open `/docs`, expand `POST /api/proposals`, and click **Try it out → Execute** without editing the default body. It requests 2300–2900 kcal and at least 110 g protein per day, a weekly budget of 75, and a 30-minute recipe limit. The omitted `week_start` resolves to the current week. Inspect the actual **Server response** (not the static Responses examples): HTTP 200 plus `assessment.passed: true` indicates a checked proposal. This does not approve the plan. `execution` distinguishes model selection from a verified fallback; without a working model key, a feasible checked plan can still be returned. If access protection is enabled, sign in at `/login` first.

Confirm targets, budget, restrictions and pantry quantities. Create a weekly proposal, inspect nutrition and budget checks, then approve it. A generated draft is not yet a saved plan. Log meals from Today; Kitchen reflects consumed pantry amounts and remaining purchases. Undo restores the quantities actually deducted.

Photo input proposes ingredient identities only. Correct matches and enter quantities before saving. Chat can explain the plan and propose a reviewed replacement; approval remains an explicit action.

## Optional local-model comparison

The Qwen adapter and historical evaluation are retained, but model weights are not distributed. To reproduce it, run `python scripts/download_model.py`, set `MODEL_PROVIDER=local`, then run `docker compose --profile ai up --build -d`. The optional model uses CPU inference and approximately 1.12 GB of downloaded weights plus runtime memory. On Windows, `setup.ps1 -WithModel` installs the optional native runtime. Old Qwen results are not GLM results.

## Tests and deployment

Install `requirements-dev.txt`, then run `python -m pytest -q` and `node --test tests/*.cjs`. Tests use isolated state and do not require live inference. Browser checks additionally require `python -m playwright install chromium`.

Local development has no access gate unless `DEMO_PASSCODE` is configured. Follow [the v1 Render guide](docs/deploy-render-v1.md) before exposing the app. A local `127.0.0.1` address works only on the computer running the server.

The checked-in default text model is the free `glm-4.7-flash`. To match the hosted text configuration, explicitly set `GLM_TEXT_MODEL=glm-4.7-flashx` in your own `.env`; this makes paid requests using your account. Vision remains `glm-4.6v-flash`. Set `FDC_API_KEY` for live USDA lookup. A successful `/health` request does not establish external model availability. Do not upload `.env` with your submission.

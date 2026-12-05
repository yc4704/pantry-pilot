# Quickstart

Use `main` for the reviewed application; `feature/mobile-cloud-integration` also contains the integration and is tracked by Render. The [hosted demo](https://pantry-pilot-demo.onrender.com/mobile) needs only the privately shared team passcode. It is one shared workspace, not a separate account for each visitor.

## Docker

1. Clone the repository and switch to the integration branch as shown in [README.md](README.md).
2. Copy `.env.example` to `.env` only if `.env` does not already exist. Set `ZHIPU_API_KEY` for AI features.
3. Run `docker compose up --build -d app`.
4. Open `http://127.0.0.1:8000/mobile` or the desktop route `/`. API schemas are at `/docs`.

After changing environment settings, run `docker compose up -d --force-recreate app`. `docker compose down` preserves the state volume; `down -v` deletes it. Never share `.env` or expanded Compose output containing credentials.

## Windows without Docker

Use Python 3.12 or newer. Run `./setup.ps1`, configure `.env`, then run `./start.ps1`. The default startup uses GLM API access and does not download a local model. Manual editing and calculations remain available without a key.

## First workflow

Confirm targets, budget, restrictions and pantry quantities. Create a weekly proposal, inspect nutrition and budget checks, then approve it. A generated draft is not yet a saved plan. Log meals from Today; Kitchen reflects consumed pantry amounts and remaining purchases. Undo restores the quantities actually deducted.

Photo input proposes ingredient identities only. Correct matches and enter quantities before saving. Chat can explain the plan and propose a reviewed replacement; approval remains an explicit action.

## Optional local-model comparison

The Qwen adapter and historical evaluation are retained, but model weights are not distributed. To reproduce it, run `python scripts/download_model.py`, set `MODEL_PROVIDER=local`, then run `docker compose --profile ai up --build -d`. The optional model uses CPU inference and approximately 1.12 GB of downloaded weights plus runtime memory. On Windows, `setup.ps1 -WithModel` installs the optional native runtime. Old Qwen results are not GLM results.

## Tests and deployment

Install `requirements-dev.txt`, then run `python -m pytest -q` and `node --test tests/*.cjs`. Tests use isolated state and do not require live inference. Browser checks additionally require `python -m playwright install chromium`.

Local development has no access gate unless `DEMO_PASSCODE` is configured. Follow [the Render guide](docs/render-deployment.md) before exposing the app. A local `127.0.0.1` address works only on the computer running the server.

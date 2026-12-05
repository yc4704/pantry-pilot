# Contributing to PantryPilot

The current combined application is on `feature/mobile-cloud-integration`. Follow [QUICKSTART.md](QUICKSTART.md) to run it. The hosted service is a shared demonstration workspace; development tests should use isolated local state.

## Changes and review

Create a focused branch from the integration branch and open a pull request describing the behavior changed, validation performed and any data assumptions. Preserve other contributors' work and avoid force-pushing shared branches. Contributors without write access can fork the repository.

For code changes, run the relevant tests and the full Python/Node suites before review:

```sh
python -m pytest -q
node --test tests/*.cjs
```

Live GLM checks are separate from automated regression tests. Identify test doubles, record provider failures, and avoid interpreting engineering test counts as model accuracy. Keep test artifacts dated and tied to their catalog/configuration.

## Data changes

Production data includes `data/recipes.json`, `data/ingredients.json` and four supplements: `reviewed_supplement.json`, `quick_supplement.json`, `internal_batch2.json` and `fitness_supplement.json`. The SQLite/JSONL archive contains candidates, not automatic planning options.

Update the relevant `data_import/promote_*.py` review rules, regenerate the supplement and run `python -m data_import.verify_library`. Retain source attribution, hashes, serving basis, food state and conversion evidence. Missing quantities, nutrition or prices must remain explicit. Update `data/english_display.json` when a reviewed source translation changes; its fingerprints prevent stale overlays.

Write documentation, comments and interface copy in English. Preserve original-language source records, stable identifiers and multilingual test fixtures. Do not rewrite historical evaluation outputs to match a later implementation.

## Private state

Do not commit keys, passcodes, `.env`, model weights, runtime environments or personal meal logs. Runtime state belongs in `state/` or the Docker volume. Use `.env.example` for configuration names without credentials. Preserve third-party licenses and attribution; public visibility alone does not grant a new code license.

# Working together on PantryPilot

This is a course-project MVP with a local, single-user app. The repository is public for review and portfolio visibility; write access is managed separately by the owner.

## First run

Follow README.md for Docker startup. To develop locally, create a Python 3.12 virtual environment, install `requirements-dev.txt`, and run `python -m pytest -q` from the repository root. The current suite has 58 tests; model weights and network inference are not required for those tests. For actual browser checks install Chromium with `python -m playwright install chromium`.

## Contribution workflow

1. Clone the repository and create a focused branch, for example `git switch -c feature/meal-variety`.
2. Keep edits focused on one task. Do not overwrite other contributors' work or force-push to main.
3. Run the relevant tests and the full suite before opening a pull request.
4. Explain what changed, how it was tested, and any new data assumptions. Include before/after examples where useful.
5. Keep source attribution, raw/cooked ingredient state, portion basis and measured-versus-estimated values explicit.

If you do not have write access, fork the public repository and open a pull request. Read access does not allow direct pushes. The owner can grant collaborator access after confirming each member's GitHub username.

## Data changes

- Production data is `data/recipes.json`, `data/ingredients.json` and `data/reviewed_supplement.json`.
- `data/recipe_library.sqlite` and `data_import/cleaned/recipes.jsonl` are the broader source archive. Candidates are not automatically eligible for meal planning.
- Edit explicit review rules in `data_import/promote_reviewed.py` and regenerate the supplement. Run `python -m data_import.verify_library` and the tests.
- Never fill missing quantities, serving counts, nutrition or prices with undisclosed guesses. Keep blocked-source reasons.
- Runtime approval state is local `state/` or the Docker volume, never a shared Git file.

## Evidence and current priorities

See VERIFICATION.md. Engineering test success is distinct from LLM recommendation quality. Historical small-catalog evaluation and the new single AI smoke case must not be mixed into one success-rate claim.

Priority work: reasonable meal portions and variety; feasible reference profiles; better source coverage; genuine price observations; stronger local-model comparisons. Photo recognition, model training and framework migrations are future scope, not implemented features.

Do not commit tokens, `.env`, model weights, personal meal plans, generated environments or runtime logs. Preserve third-party attribution. Public visibility does not substitute for selecting a code license with the team.

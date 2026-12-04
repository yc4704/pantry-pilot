# Mobile frontend (v0)

Branch `feature/mobile-frontend`, built on `feature/mobile-today-backend`. Plain HTML/CSS/JS served by the
existing FastAPI app, so there is no build step. The old desktop page at `/` is unchanged.

## Run it

```bash
pip install -r requirements.txt
python scripts/seed_mobile_demo.py      # optional: saves a checked plan for this week, no GLM key needed
uvicorn app.main:create_app --factory --port 8000
# open http://localhost:8000/mobile   (Chrome DevTools → device toolbar → iPhone for the phone view)
```

With Docker (run from the repo folder; stop any local uvicorn on port 8000 first):

```bash
docker compose up -d --build
docker compose exec app python scripts/seed_mobile_demo.py   # add --force to replace this week's plan
# open http://localhost:8000/mobile
```

The seed script runs the normal API path: it saves a profile, then calls `/api/proposals` and approve. A
deterministic starter menu stands in for the model, and the real repair tools and checks decide whether the
plan passes. The demo targets (training 1700–2300 kcal / 90 g, rest 1500–2000 kcal / 75 g) are sized to what
the current 48-recipe catalog can satisfy. Higher targets currently fail; see "Known limits" below.

## Files

| File | Role |
|---|---|
| `static/mobile/index.html` | App shell |
| `static/mobile/api.js` | **Every** backend call. Sends `timezone` on each request; normalises errors to `ApiError` (409 conflict, 422 invalid, 503 model down) |
| `static/mobile/app.js` | Hash router and pages: `#/today`, `#/meal/<slot>`, `#/week`, `#/shop`, `#/me`, `#/avo` |
| `static/mobile/avo.js` | Avo SVG states: training, rest, happy, worried, cooking, plus an avatar crop |
| `static/mobile/style.css` | Design tokens from the v0 design canvas |
| `scripts/seed_mobile_demo.py` | Demo data without an LLM |
| `app/main.py` | Adds a `GET /mobile` route; no other backend change |

## Page → endpoint map

| Page / action | Endpoint |
|---|---|
| Today | `GET /api/today` |
| Log button (full portion, with Undo) | `PUT /api/meal-logs` and `DELETE /api/meal-logs` |
| Meal detail: log a portion | `PUT /api/meal-logs` with portion 1, 0.75, 0.5 or 0.25 |
| Check-in in Avo's bubble | `POST /api/checkins`; a `day_adjust` proposal opens a confirm sheet |
| Swap this meal | `POST /api/proposals/replace-meal`, then confirm sheet |
| Change servings | `GET /api/plans/week`, then `POST /api/proposals/manual` with one meal resized, then confirm sheet |
| Confirm on any sheet | `POST /api/proposals/{id}/approve` |
| Week | `GET /api/plans/week`; a draft loads `GET /api/proposals/{id}` |
| Plan this week | `GET /api/profile`, then `POST /api/proposals` (needs GLM) |
| Shop | `assessment.groceries` from `GET /api/plans/week` |
| Me | `GET /api/profile`, then `PUT /api/profile` (full replace, versioned) |
| Ask Avo | `POST /api/chat` and `GET /api/chat/{id}` (needs GLM); proposal cards use approve |

## Rules the UI follows

- Every number comes from the backend; the UI only rounds it. The single exception is the "Adds about N kcal"
  hint on the portion picker, which is a display estimate; the saved log uses the backend's snapshot.
- Nothing changes the saved menu without a confirm sheet. A sheet whose proposal fails its checks shows why, and
  offers only "Keep my menu".
- The calorie card compares eaten and `projected` against the target range. Carbs and fat show eaten vs planned,
  because no targets exist for them.
- On 409 the UI tells the user something changed and refreshes. It never retries an old proposal.
- On 503 (model unavailable), chat and plan generation explain it and point to non-LLM paths (Swap, the seed script).

## Known limits (retested 2026-12-04 on backend d672e6f)

1. **Lifter-level targets now work.** The four screenshot targets (up to 2300–2900 kcal / 110 g) and mixed
   training/rest weeks (training 2400–2800 / 130 g, rest 2100–2500 / 110 g) all plan successfully. The demo seed
   now uses training 2300–2900 / 110 g and rest 2000–2600 / 100 g.
2. **Rest → training after breakfast is logged can still fail.** The two remaining mains top out at about
   858 + 850 kcal, so a 525 kcal breakfast cannot reach a 2300 kcal floor. The same switch before any meal is
   logged succeeds. The UI says the logged meals are the reason. Asking the check-in early in the day avoids it;
   a snack slot (v1) would remove it.
3. **High targets plus a milk or wheat allergy still fail**, because most new high-energy plates contain milk or
   wheat. Peanut, fish and shellfish exclusions pass.
4. **3 recipes still have Chinese-only titles and steps** (清炒花菜, 糖拌西红柿, 意式肉酱面). Bilingual titles show
   their English half.
5. **Chat and weekly generation need GLM.** Rerun `scripts/check_backend_workflows.py --live-glm` before the demo.
6. Pantry editing and the fridge photo stay on the desktop page (`/`) for v0.
7. The changing-servings sheet shows the day's planned total, not eaten plus remaining.

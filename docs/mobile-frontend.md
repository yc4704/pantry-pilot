# Mobile frontend (v0)

Branch `feature/mobile-frontend`, built on `feature/mobile-today-backend`. Plain HTML/CSS/JS served by the
existing FastAPI app, so there is no build step. The combined English/cloud version is on
`feature/mobile-cloud-integration`; it retains the mobile design and repairs the desktop page at `/`.
See [deployment](render-deployment.md) and [verification](cloud-integration-verification.md).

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

The seed script runs the normal API path: it saves a profile, then calls `/api/proposals` and approve. If the
pantry is empty it also stocks a deterministic demo kitchen: today's breakfast ingredients in full, the rest of the
week's ingredients rotating full / half / none, and every other spice. That makes Kitchen show full, low and empty
baskets, and logging breakfast visibly shrinks some of them. A
deterministic starter menu stands in for the model, and the real repair tools and checks decide whether the
plan passes. The demo targets are training 2300–2900 kcal / 110 g and rest 2000–2600 kcal / 100 g,
with 56 production records (41 standalone options). Startup seeding preserves existing profiles, any
approved plan and current-week drafts; use `--force` only for an intentional demo reset.

## Files

| File | Role |
|---|---|
| `static/mobile/index.html` | App shell |
| `static/mobile/api.js` | **Every** backend call. Sends `timezone` on each request; normalises errors to `ApiError` (409 conflict, 422 invalid, 503 model down) |
| `static/mobile/app.js` | Hash router and pages: `#/today`, `#/meal/<slot>`, `#/week`, `#/kitchen`, `#/kitchen/buy`, `#/me`, `#/avo` (`#/shop` redirects to `#/kitchen/buy`) |
| `static/mobile/food.js` | Pure helpers: the one emoji / kitchen-zone / store-section map, amount formatting, recipe-step parsing, pantry merge. Tested by `tests/mobile_food.test.cjs` |
| `static/mobile/avo.js` | Avo SVG states: training, rest, happy, worried, cooking, plus an avatar crop |
| `static/mobile/style.css` | Design tokens from the v0 design canvas |
| `scripts/seed_mobile_demo.py` | Demo data without an LLM |
| `app/main.py` | Adds `GET /mobile`; the backend endpoints below are documented in the next-sprint handoff |

## Navigation

Bottom nav: Today · Week · **camera button** · Kitchen · Me. The camera button opens a sheet with *Scan with camera*
and *Add manually*. A floating Avo avatar (bottom-right, above the nav) opens Ask Avo on every page except Ask Avo
itself and while a sheet is open.

## Page → endpoint map

| Page / action | Endpoint |
|---|---|
| Today | `GET /api/today` |
| Log button (full portion, with Undo) | `PUT /api/meal-logs` and `DELETE /api/meal-logs`; the toast says how many items came off the shelf |
| Meal detail: `✓ Log meal` popover (4 portion chips log immediately; Remove log) | `PUT` / `DELETE /api/meal-logs` |
| Meal detail: `× N servings ▾` popover, then Check | `GET /api/plans/week`, then `POST /api/proposals/manual` with one meal resized, then confirm sheet |
| Meal detail: `🔄 Swap` sheet (3 verified options) | `POST /api/proposals/replace-options`; Confirm & save calls `POST /api/proposals/replace-meal` with `recipe_id`, then approve |
| Meal detail: "What you'll need" shelf | `GET /api/pantry` (✓ when the pantry covers this meal's amount; spices are have / don't have) |
| Swap sheet: "None of these?" | Opens `#/avo` with a "Changing: Fri dinner · title" chip; chat sends `date` and names the meal |
| Check-in in Avo's bubble | `POST /api/checkins`; a `day_adjust` proposal opens a confirm sheet |
| Confirm on any sheet | `POST /api/proposals/{id}/approve` |
| Week | `GET /api/plans/week`; a draft loads `GET /api/proposals/{id}` |
| Plan this week | `GET /api/profile`, then `POST /api/proposals` (needs GLM) |
| Kitchen · Shelves | `GET /api/groceries` (remaining unlogged meals from today, against the current pantry), `GET /api/pantry`, `GET /api/today` (last log's `pantry_used` banner, Undo = `DELETE /api/meal-logs`) |
| Kitchen · To buy | `GET /api/groceries`; ticking a row and "Put on shelf" refetches `GET /api/pantry`, then `PUT /api/pantry` with the amount added; Undo subtracts it the same way |
| Scan with camera | Photo is downscaled to JPEG on the phone, `POST /api/pantry/recognize` (needs GLM), then a scan card in Ask Avo; Save refetches the pantry and `PUT /api/pantry` with amounts merged in |
| Add manually | `GET /api/catalog` ingredients (search), `GET /api/pantry`, then `PUT /api/pantry` |
| Me | `GET /api/profile`, then `PUT /api/profile`; Save refetches first and applies the edits onto the latest settings, so a meal log's pantry change is never overwritten |
| Ask Avo | `POST /api/chat` and `GET /api/chat/{id}` (needs GLM); proposal cards use approve |

## Rules the UI follows

- Every number comes from the backend; the UI only rounds it. The single exception is the "Adds about N kcal"
  hint on the portion picker, which is a display estimate; the saved log uses the backend's snapshot.
- Nothing changes the saved menu without a confirm sheet. A sheet whose proposal fails its checks shows why, and
  offers only "Keep my menu".
- The calorie card compares eaten and `projected` against the target range. Carbs and fat show eaten vs planned,
  because no targets exist for them.
- On 409 the UI tells the user something changed and refreshes. It never retries an old proposal.
- Every meal log changes the pantry and the settings version, so pantry writes always refetch `GET /api/pantry` and
  apply the change (add, subtract, merge) to the latest items. One automatic retry covers a log landing in between.
- Recipe amounts are `quantity × planned servings ÷ source_servings`; pounds under 1 show as ounces.
- Kitchen counts only unlogged meals from today onward. Spices (catalog unit `tsp`) are have / don't have and are
  never deducted.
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
4. **English display is corrected on the integration branch.** Nine reviewed translations cover titles and
   steps; legacy saved titles resolve through the catalog. Source text remains available for provenance.
5. **Chat and weekly generation need GLM.** Rerun `scripts/check_backend_workflows.py --live-glm` before the demo.
6. **Scan cards and photos are client-side only.** They live in the Ask Avo page state and are lost on reload; the
   text conversation is restored. Chat cannot edit scan results: while a scan card is unsaved, typed corrections get
   "change it in the card". Recognition returns no amounts, so every matched row starts empty and blocks Save until
   the user enters one; items without a catalog match are greyed out and never saved.
7. **"Bought" in To buy lasts for the session.** The pantry change is saved; the Bought group and its Undo are
   client-side and clear on reload.
8. **Swap-sheet shelf badges are estimates on the client**: "🧺 N/M on shelf" / "🛒 Buy N · $X" compare the option's
   main ingredients with the current pantry at catalog or quoted prices. The option's kcal, protein, servings and
   minutes come from the backend.
9. **The meal page's "N items are on your To buy list" is a link, not an add.** The To buy list already includes
   every unlogged meal from today on, so there is nothing to add.
10. The desktop source-review renderer now accepts composition records with `production_ids` and no
    `raw_ingredients`; the prior undefined `.map` error is fixed and covered by a regression.
11. The changing-servings sheet shows the day's planned total, not eaten plus remaining.

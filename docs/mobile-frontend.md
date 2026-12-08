# Mobile frontend (v1)

Branch `feature/v1` (stages 1–6 of `docs/handoff/v1-handoff.md`), built on `feature/mobile-cloud-integration`.
Plain HTML/CSS/JS served by the FastAPI app, so there is no build step. Deployment:
[Render guide](deploy-render-v1.md) (current) and [older notes](render-deployment.md).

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

## Demo data / my data

Two workspaces, each its own SQLite file, chosen **per browser** with the `pp_mode` cookie:

| Mode | Database | What it shows |
|---|---|---|
| 🧪 Demo data (default for a new browser) | `DEMO_DB` (`/app/state/demo.db` in Docker) | Seeded profile, a planned week, a stocked kitchen. No first-run setup. Reading `GET /api/mode` plans the current week if it has no plan yet |
| 🙋 My data | `STATE_DB` (`/app/state/planner.db`) | The user's own profile and kitchen. The first open goes through onboarding |

Switch in **Me → ⚙️ Settings → Data**. Switching reloads the page and never copies or deletes the other set.
"Reset demo data" deletes only the demo file and re-seeds it. Without `DEMO_DB` the app has one workspace
(the switch is hidden). Usage metrics are per workspace. On Render's free plan both files are wiped on redeploy;
the demo rebuilds itself, my data does not.

## Files

| File | Role |
|---|---|
| `static/mobile/index.html` | App shell |
| `static/mobile/api.js` | **Every** backend call. Sends `timezone` on each request; normalises errors to `ApiError` (409 conflict, 422 invalid, 503 model down) |
| `static/mobile/app.js` | Hash router and pages: `#/today`, `#/meal/<slot>` and `#/meal/<slot>@YYYY-MM-DD`, `#/week`, `#/kitchen`, `#/kitchen/buy`, `#/me`, `#/dish/…`, `#/avo`, `#/welcome/N` (`#/shop` redirects to `#/kitchen/buy`) |
| `static/mobile/food.js` | Pure helpers: the one emoji / kitchen-zone / store-section map, amount formatting, recipe-step parsing, pantry merge. Tested by `tests/mobile_food.test.cjs` |
| `static/mobile/avo.js` | Avo SVG states: training, rest, happy, worried, cooking, plus an avatar crop |
| `static/mobile/onboarding.js` | First-run setup `#/welcome/N` (PNG 01–07); sends `onboarding_step` / `onboarding_done` events |
| `static/mobile/me.js`, `profile.js` | Me page (PNG 08–09), Settings with the Data switch; pure profile helpers |
| `static/mobile/otherfood.js` | "Other food" sheet: name, amount, unit, nutrition from USDA, a label photo or typed numbers |
| `static/mobile/dishes.js` | My dishes `#/dish/new`, `#/dish/<id>` (PNG 10–11) |
| `static/mobile/change.js` | Ranked change-meal list helpers (PNG 12–13). Tested by `tests/mobile_change.test.cjs` |
| `static/mobile/extras.js` | Off-plan food card, labels and gauge segment. Tested by `tests/mobile_extras.test.cjs` |
| `static/mobile/style.css` | Design tokens from the design canvas |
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
| Meal detail: `🔄 Swap` sheet (ranked list: your dishes that fit, other fits, off-target in red/amber; search + filters) | `POST /api/proposals/replace-options` with `query` / `filter`; Confirm & save (or "Save anyway · N kcal over" with `accept_off_target`) calls `POST /api/proposals/replace-meal`, then approve |
| Meal on a later day (from Week) | same as above for `slot@date`; logging only for today |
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
| Onboarding `#/welcome` | `POST /api/targets/preview`, `POST /api/foods/match`, then `GET`/`PUT /api/profile` on "Looks good" |
| Me · Settings · Data | `GET /api/mode`, `PUT /api/mode` (sets the cookie), `POST /api/mode/reset-demo` |
| Kitchen · Other food (USDA / label / typed) | `POST /api/nutrition/lookup`, `POST /api/nutrition/label`, then `PUT /api/pantry` with `pantry_other` |
| Scan: suggestions for unmatched rows | `POST /api/pantry/suggest` |
| My dishes: list, add, edit, delete | `GET /api/user-recipes`, `POST /api/user-recipes/preview`, `POST`/`PUT`/`DELETE /api/user-recipes[/{id}]`; background drafts `POST /api/user-recipes/drafts`, `GET`/`DELETE /api/user-recipes/drafts/{id}` |
| Custom dish from chat | `POST /api/custom-dishes` (background draft), then `POST /api/proposals/custom-meal`; approve with `save_dish` |
| Off-plan food (Today "＋ Log something off-plan", chat card) | `POST /api/extra-logs/preview`, `POST /api/extra-logs` (may return an `extra_adjust` proposal), `DELETE /api/extra-logs/{id}` (Undo, today only) |
| Usage metrics | `POST /api/events` (page events, counts only), `GET /api/metrics[?since=ISO]` |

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

## Usage metrics (handoff section 5)

Stored in the `events` table of each workspace, counts and labels only (no food names, chat text or photos).
`GET /api/metrics` summarises: onboarding runs, completion rate and the step with the biggest drop; target mode
and switches to manual; off-plan logs per ISO week and the share with `source = estimate`; adjustment offered /
confirmed / dismissed; scan rows matched / other / ignored; user dishes added and how many weekly plans use them.

## v1 limits

1. **Chat, scan, custom dishes and weekly generation need GLM** (`glm-4.7-flash`). It is often rate-limited
   (HTTP 429); the app then says "Avo is busy" and the non-LLM paths still work.
2. **USDA lookups need `FDC_API_KEY`.** Without it, nutrition falls back to the catalog or an Avo estimate.
3. **Off-plan food is logged for today only**, and only today's adjustment is offered.
4. **Metrics are per workspace, not per person**: everyone using one shared link counts as one user.
5. **Render free plan**: the disk is wiped on redeploy or restart. Demo data reseeds; my data is lost.

## Known limits from v0 (retested 2026-12-04 on backend d672e6f)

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

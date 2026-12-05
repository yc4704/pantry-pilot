# Next sprint handoff: Kitchen, scan-in-chat, meal detail v2

Integration update (2026-12-04): this is a historical planning handoff. The current implementation,
English display fixes and guarded cloud startup are summarized in
[cloud-integration-verification.md](../cloud-integration-verification.md). Use the latest tests and
deployment guide rather than the historical counts or unresolved display notes below.

Written 2026-12-04 by the planning session (Claude) for the coding session (Claude Code) on
branch `feature/mobile-frontend`. Course delivery is **2026-12-07**. Read this file fully before
changing code. When a decision below is unclear, ask Xinyue rather than guessing.

## 0. Where things stand

- Mobile app: `static/mobile/` (`index.html`, `api.js`, `app.js`, `avo.js`, `style.css`), served at
  `/mobile`. Plain JS modules, no build step. All fetches go through `api.js`.
- Backend: FastAPI in `app/`. Profile, pantry and settings live in the `settings` table. Meal logs live in
  `meal_logs`. Plans are immutable rows in `plans`. All writes use a version check (409 on conflict).
- Docs: `docs/mobile-frontend.md` covers the current page-to-endpoint map and known limits.
  `docs/mobile-today-api.md` and `docs/training-checkin-api.md` describe the backend contracts.
- Run: `docker compose up -d --build`, then `docker compose exec app python scripts/seed_mobile_demo.py`,
  then open http://localhost:8000/mobile. Without Docker:
  `python scripts/seed_mobile_demo.py --db state/demo.db`, then
  `STATE_DB=state/demo.db uvicorn app.main:create_app --factory --port 8000`.
- GLM key: `.env` holds `ZHIPU_API_KEY=...`, which Git ignores. Chat, week generation and photo recognition need it.
- Tests: `python -m pytest -q` (180 should pass) and `node --test tests/*.cjs`.

## 1. Design source

The design canvas lives at https://claude.ai/artifact/QwDpxKEMxzmVVas79bPQVs. It is private to Xinyue;
ask her for screenshots if you need to see it. The boards and what each one shows:

| Board | Screen |
|---|---|
| Main | Today (existing) |
| Week | This week (existing) |
| Assistant | Ask Avo with a proposal card (existing) |
| Profile | Me (existing) |
| **Kitchen** | Kitchen tab, *Shelves* view |
| **Groceries** | Kitchen tab, *To buy* view |
| **ScanSheet** | Camera button, bottom sheet with 2 choices |
| **ScanChat** | Scan result card inside Ask Avo |
| **AddManual** | Add manually sheet |
| **Meal** | Meal detail v2: one action row, ingredient shelf, recipe card |
| **MealLog** | Log meal: portion popover |
| **MealServings** | Servings popover |
| **MealSwap** | Swap: 3 verified options sheet |
| **AvoSwap** | "None of these": chat with a "Changing: Fri dinner" chip |

Visual language, already in `style.css`: cream background `#F6F3E8`, green `#3F7D1C`, outline
`#23400F`, mint `#E3EFC8`, coral `#B8472E`, Nunito, 2.5px dark borders with a `0 4px 0` shadow on
cards, pill buttons. Emoji stand in for food images in v0; keep the emoji map in one place so it can be
swapped for drawn icons later.

## 2. Decisions already made (do not reopen)

1. **Bottom nav:** Today · Week · **camera button (centre)** · **Kitchen** · Me. The old "+" menu and the
   Shop tab are removed.
2. **Floating Avo:** a 64px round avatar, bottom-right, above the nav, on every page except Ask Avo and
   when a sheet is open. Tap opens `#/avo`. Add bottom padding so it never covers the last Log button.
3. **Kitchen tab** has two views:
   - *Shelves:* grouped zones (Fridge, Pantry shelf, Spice rack). One basket per ingredient. The fill
     shows whether there is enough for the **remaining meals this week**: 3 emoji means enough, 1 emoji
     means running low, a dashed empty basket means buy. Items used by today's meals get a yellow
     "Today" tag. A banner shows what the last meal log took off the shelf, with Undo.
   - *To buy:* grouped by store section. Each row is a checkbox, then name, amount to buy (plus how much
     you already have), which meals use it, cost, and the emoji on the right. Ticking opens an inline
     "How much did you buy?" stepper (defaults to the shortfall, editable). "Put on shelf" adds that
     amount to the pantry; the row moves into a "Bought" group, with Undo. Budget card on top: left to
     buy, against the weekly budget.
   - The list counts only **unlogged meals from today onward**.
4. **Spices** are ingredients whose catalog unit is `tsp`. They are tracked as have / don't have: no
   quantities, and **no deduction**.
5. **Pantry deduction on meal log is in v0** (backend task A).
6. **Scan:** the camera button opens a sheet with "Scan with camera" and "Add manually".
   - Camera: use `<input type="file" accept="image/*">`, which on a phone gives Take Photo / Library.
     Send the photo to `POST /api/pantry/recognize`, then go to `#/avo`. Post the photo thumbnail as a
     user message, then an Avo message with a **scan card**: checkbox, emoji, name, quantity stepper and
     unit per row. Rows with no amount are highlighted and block saving. Items with `ingredient_id: null`
     are greyed out ("Not in our recipes") and never saved. Save merges amounts into the pantry with
     `PUT /api/pantry`. The card then collapses to "Saved N items to your kitchen ✓ · View shelves".
   - Scan cards are client-side only in v0, so they are lost on reload. That is fine; document it.
   - If the user types a correction ("the green one is kale"), Avo replies: change it in the card. Chat
     cannot edit scan results in v0.
   - **No** "re-plan with these items?" follow-up in v0.
   - Add manually: a sheet that searches catalog ingredients, then a quantity stepper showing
     "You have X → Y after", then "Add to kitchen". It does not go through chat.
7. **Meal detail v2:**
   - The hero card carries **one row of 3 small buttons**:
     - `✓ Log meal`: a popover with 4 portion chips. Tapping a chip logs it immediately. Once logged the
       button reads "✓ Ate 3/4"; tap again to change the portion or remove the log.
     - `× 2.5 servings ▾`: a popover with a stepper and "Check", which runs the existing manual-proposal
       flow.
     - `🔄 Swap`: opens the 3-options sheet.
   - After the meal is logged, Servings and Swap are disabled: "Already eaten — remove the log to change
     it".
   - "What you'll need" is a mini shelf: main ingredients in baskets with a ✓ (in pantry) or a 🛒 Buy
     badge, spices as small jars, and an "Add X to your list" link.
   - Steps are a cartoon **recipe card**: coral header, lined paper, an emoji tile per step with a yellow
     number sticker. Ingredient names in the step text become emoji chips. Durations
     ("five minutes", "10 min", "15–20 minutes") become ⏱ chips. Each step has a done checkbox.
   - A first step that is only a note (starts with "Amounts listed", "Use this ingredient list", "For this
     explicitly", or contains no verb) renders as grey small print above the steps, not as step 1.
   - **Swap sheet:** 3 verified options (backend task B). Each card shows title, kcal and protein, the kcal
     change vs now, servings, minutes, and either "🧺 N/M on shelf" or "🛒 Buy N · $X". Pick one, then
     Confirm & save. Confirm calls `POST /api/proposals/replace-meal` with `recipe_id`, then `/approve`.
   - The link under the options is "None of these? Tell Avo what you feel like ›". It opens `#/avo` with
     a context chip "Changing: Fri dinner · <title>" above the input. No placeholder hint text. Send `date`
     with the chat request. The existing chat already supports replacing one meal with a named catalog
     recipe. A proposal is saved only through the card's button, never by typing.
8. Copy is English only. Never invent recipes or nutrition; every number comes from the backend or the
   catalog.

## 3. Backend tasks

### A. Pantry deduction on meal log (`app/daily.py`, `app/store.py`)

- In `Store.write_log`, inside the **same** `BEGIN IMMEDIATE` transaction, read settings, adjust
  `profile['pantry']` and write settings back with `version + 1`. Use the existing `_settings` helper and
  the same SQL as `write_settings`.
- The amount used for each recipe ingredient is
  `quantity * planned_servings / recipe['source_servings'] * portion`. Every recipe has
  `source_servings`. Skip ingredients whose catalog unit is `tsp` (spices).
- Deduct `min(have, need)`. Store what was actually taken on the log record as
  `pantry_used: [{ingredient_id, amount, unit}]`, so undo is exact. Remove pantry items that reach 0, or
  keep them at 0; pick one and be consistent. Shelves treat 0 as missing.
- Changing the portion of an existing log: first restore the previous `pantry_used`, then deduct for the
  new portion.
- `Store.delete_log`: restore `pantry_used` in the same transaction.
- Settings `version` changes on every log, so the Me page and pantry writes must refetch before saving.
  Their 409 handling already exists; keep it.
- Update the module docstring in `daily.py`, which currently says "no inventory mutation".
- Tests (`tests/`):
  - log full portion deducts;
  - changing to 3/4 restores and re-deducts;
  - undo restores exactly;
  - an ingredient not in the pantry is skipped;
  - a shortfall is clamped to 0;
  - spices are untouched;
  - a stale plan version leaves the pantry unchanged (409).

### B. Swap options (`app/replacements.py`, `app/main.py`)

- `replacement()` already loops over up to 24 candidates and keeps the best one. Factor out the search,
  keep the best passing `(score, servings, assessment)` **per recipe**, sort by score and return the top
  3. The score is `(abs(servings - old.servings), priority, cost)`.
- New route: `POST /api/proposals/replace-options`, body `{date, meal, plan_version, timezone}`. Reuse
  `ReplaceMealInput` without `recipe_id`. It returns
  `{current: {recipe_id, title, servings, kcal, protein_g}, options: [{recipe_id, title, servings, kcal, protein_g, minutes, day_kcal, day_protein_g, estimated_purchase_cost}]}`.
  It persists nothing.
- Selecting an option uses the existing `replace-meal` with `recipe_id`. Its scoring picks the same
  servings, and it re-verifies before creating the proposal.
- Tests: returns ≤3 distinct passing options; excludes the current recipe; 409 on a logged or past meal;
  options agree with what `replace-meal` creates for the same `recipe_id`.

### C. Remaining-week groceries (`app/main.py`, small)

- `GET /api/groceries?week_start=&timezone=` returns `assess(...)['groceries']` and the estimated cost,
  for the approved plan's **unlogged meals from today onward**, against the **current settings pantry**,
  not the pantry snapshot inside the plan.
- Kitchen *Shelves* and *To buy* both read from this. Do not reuse the plan's frozen assessment.
- Don't use `/api/assess` for this: `PlanInput` expects a plan, and it would report missing-slot
  violations.

## 4. Frontend tasks (in order)

1. **Fix the existing bug:** ingredient amounts on the meal page must divide by `source_servings`.
   Today `app.js` shows `quantity * servings`, so beef shows 1.9 lb where it should be 4.3 oz.
2. Nav and floating Avo (§2.1–2.2).
3. Emoji and zone map: one module (for example `static/mobile/food.js`) mapping `ingredient_id` to an emoji
   and a zone (`fridge`, `shelf`, `spice`). Spices are `unit === 'tsp'`. Keyword fallback by name, with a
   default of 🥫 on the shelf.
4. Kitchen *Shelves* and *To buy* (§2.3), using `GET /api/groceries`, `GET /api/pantry` and `PUT /api/pantry`.
5. Scan sheet, scan-in-chat card and add manually (§2.6).
6. Meal detail v2: action row, popovers, ingredient shelf, recipe card (§2.7).
7. Swap options sheet and the Avo context chip (§2.7).
8. Update `docs/mobile-frontend.md`: page map, the new endpoints and known limits.

## 5. Known gotchas

- Bilingual titles ("中文 / English"): show the English half (`cleanTitle` in `app.js`). Three recipes are
  still Chinese-only: 清炒花菜, 糖拌西红柿, 意式肉酱面.
- Rest → training check-in can fail after breakfast is logged, because the remaining mains are too small.
  The UI already explains this.
- High targets combined with a milk or wheat allergy still fail to plan.
- Free GLM models rate-limit. Run eval and live checks serially.
- Every proposal goes proposal → confirm → `/approve`. On 409, refresh and never retry the old proposal.
- `compose.yaml` binds `127.0.0.1:8000`. To test on a phone, run uvicorn with `--host 0.0.0.0` on the same
  Wi-Fi.

## 6. Done when

- All tests pass, plus the new backend tests.
- In Docker with the seed data: log breakfast and the baskets shrink, with an Undo banner; undo restores
  them.
- Tick an item in To buy and it appears on the shelf.
- Scanning a real photo (GLM key set) gives a scan card in chat; saving fills the shelves.
- Swap shows 3 options; confirming one updates Today.
- "None of these" opens chat with the context chip.
- No console errors on any page, at a 390px wide viewport.

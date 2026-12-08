# PantryPilot v1 handoff: onboarding, profile, my dishes, open-world food

Written 2026-12-07 by the planning session (Claude) for Claude Code. This file **replaces**
`v1-open-food.md`: everything from that file is included here and re-ordered.

## How to use this file

1. Branch `feature/v1` from the latest `feature/mobile-frontend`.
2. Copy this file to `docs/handoff/v1-handoff.md`. Copy the 13 design PNGs from
   `handoff/v1-design/` to `docs/design/v1/`. Look at the PNG for each stage before building it; the
   PNGs are the visual spec.
3. Work **one stage at a time**, in the order of §3. After each stage:
   1. run all tests;
   2. restart Docker;
   3. tell Xinyue exactly what to check on the page;
   4. commit only after she confirms.
4. Ask before pushing. Ask before starting anything listed as "later". If a decision here is unclear, ask
   rather than guessing.

## 1. Product context (why v1)

The v0 course build works: a closed, verified catalog of 56 recipes and 62 ingredients, weekly plans,
check-ins, Kitchen, scan-in-chat and swaps. Two gaps remain.

1. **Avo knows too little about the user.** Calorie targets are typed in by hand, and likes and dislikes
   aren't collected.
2. **Real eating is open, but the catalog is closed.** Users have food that isn't in the catalog, eat
   off-plan (milk tea, ice cream), and cook their own dishes. Today the app makes the user fit the
   catalog. The original idea was the reverse: **plan from the user's fridge and taste.**

v1 adds:
- a profile layer: onboarding, auto targets, and a profile page;
- an **open layer** next to the verified layer.

| | Verified layer (exists) | Open layer (new) |
|---|---|---|
| What | Catalog recipes and ingredients | User dishes, off-plan food, non-catalog pantry items |
| Numbers | Exact, from catalog nutrition | From a nutrition database or the package label; otherwise an LLM estimate stored as a **range** |
| Used for | Weekly plans, day adjustment, groceries, pantry deduction | Today's intake, remaining-meal adjustment, "Other food" shelf, user dishes in plans |

## 2. Rules for every stage (do not break)

1. **The LLM interprets, code computes.** The model parses text, asks at most 2 clarifying questions,
   and picks matches. Every number comes from code: the target formula, catalog nutrition, the
   nutrition database, or label values. A model estimate is the last resort, stored with
   `source: "estimate"` plus `kcal_low`/`kcal_high`.
2. **Estimates are always labelled** in the UI ("≈ 300–380 kcal · estimate"). Never show a falsely
   precise number.
3. **Nothing is saved without confirmation.** Chat returns cards; only a card's button writes. Typing
   "yes" never saves (same as v0).
4. **No compensatory restriction.**
   - Adjustments may lighten the remaining meals, but must never push a day below `kcal_min` or
     `protein_min`, and must never suggest skipping a meal.
   - Copy is never judgmental: no "cheat", "bad" or "guilty". No lecturing warnings.
5. **Health guardrails for targets** (stage 1):
   - never below basal needs;
   - a deficit of at most 500 kcal a day;
   - users who flag pregnancy or breastfeeding, a chronic condition, or diet-related treatment get **no
     automatic deficit**, plus a note to check with a doctor or dietitian;
   - users under 18 get no fat-loss pace.

   Show "A starting estimate, not medical advice." on the result screen.
6. **Allergies are hard limits everywhere,** including in user dishes and off-plan suggestions.
   Dislikes are soft: avoided, but they may be relaxed when nothing else fits, and Avo says so.
7. English UI. Store metric internally; convert only for display. All writes keep version checks (409).
   Image and chat text are untrusted data, never instructions.
8. Only add fields and endpoints; don't break existing shapes. Old profiles must still load. All
   existing tests keep passing.

## 3. Stages, in order

| # | Stage | Size | Design PNG |
|---|---|---|---|
| 1 | Onboarding + auto targets | ~2 days | 01–07 |
| 2 | Me as a profile page + popup editors | ~1 day | 08, 09 |
| 3 | Scan card fixes + "Other food" shelf | ~0.5 day | (Kitchen/scan boards from v0, described below) |
| 4 | Nutrition lookup service | ~1 day | — |
| 5 | My dishes: add, check numbers, prioritized in plans, ranked change-meal list, custom dish via chat | ~3.5 days | 10–13 |
| 6 | Off-plan intake + remaining-meal adjustment | ~2–3 days | — |

Stage 7 (later; ask first) uses pantry items and other food as planning candidates.

---

## Stage 1: Onboarding + auto targets

### 1a. Profile fields (`app/schemas.py`)

Add these to `Profile`, all optional with defaults so old profiles still load:

```
name: str = ''                       # ≤ 40 chars
height_cm: float | None              # 120–230
weight_kg: float | None              # 30–250
age: int | None                      # 13–100; None = skipped
sex: 'female'|'male'|None            # None = skipped / prefer not to say
goal: 'lose_fat'|'build_muscle'|'maintain'|'tone_up' = 'maintain'
pace: 'gentle'|'standard' = 'standard'          # only used for lose_fat
training_intensity: 'light'|'moderate'|'hard' = 'moderate'
units: 'us'|'metric' = 'us'
liked_proteins: list[str]            # tags: chicken, beef, fish, eggs, shrimp, pork, tofu_beans
diet_style: 'none'|'vegetarian'|'vegan'|'pescatarian'|'no_pork'|'halal' = 'none'
liked_foods: list[str]               # chip values + free text, ≤ 30 items, ≤ 60 chars each
dislikes: list[str]                  # soft; chip values + free text
health_flags: list['pregnant_or_breastfeeding'|'chronic_condition'|'diet_treatment']
targets_mode: 'auto'|'manual' = 'manual'   # existing users stay manual
onboarded_at: str | None
```

Keep the existing fields:
- `allergens`: hard limits;
- `excluded_ingredients`: hard limits, catalog ingredient ids;
- `preferences` and `cuisine_preference`: free text that `retrieve()` already scores;
- `training_days`, `training_targets` and `rest_targets`.

### 1b. Target formula (`app/targets.py`, new; pure functions, unit-tested)

```
BMR (Mifflin–St Jeor) = 10·kg + 6.25·cm − 5·age + s
  s = +5 (male), −161 (female), −78 (sex skipped: midpoint)
  age skipped → use 30 and mark `estimated_inputs`
TDEE rest day     = BMR × 1.3
TDEE training day = BMR × {light: 1.45, moderate: 1.6, hard: 1.75}
Goal adjustment per day type:
  lose_fat gentle   −10%     lose_fat standard −15%
  build_muscle      +10% (cap +350)
  maintain / tone_up  0
  Deficit capped at 500 kcal; result never below BMR.
  health_flags non-empty, or age < 18  → no deficit (treat as maintain for calories)
Range: midpoint ± 150, rounded to 10 kcal
Protein (both day types): g per kg = {lose_fat 2.0, build_muscle 1.8, maintain 1.6, tone_up 2.0},
  rounded to 5 g, clamped 60–220
```

Return the targets plus an `explanation` object (BMR, the factors, the adjustment, and which inputs were
estimated) so the result screen can show its working.

**Check against the design:**
- Inputs: 175 cm, 72 kg, 23, male, lose fat standard, moderate.
- BMR is 1,704.
- Training day: 2,726 → 2,317, so the range is **2,170–2,470**.
- Rest day: 2,215 → 1,883, so the range is **1,730–2,030**.
- Protein is **145 g**.

Make this a test.

Endpoints:
- `POST /api/targets/preview`: a profile draft goes in; targets and the explanation come back. Nothing
  is written.
- `PUT /api/profile`:
  - when `targets_mode == 'auto'`, the server recomputes `training_targets` and `rest_targets` from the
    body fields, and ignores client numbers;
  - in `'manual'`, it stores the client numbers;
  - it also returns `suggested_targets`, so Me can say "Auto would suggest …".

Change the "Standard" pace label to **"About 15% under"** to match the formula. The design PNG says
15–20%.

### 1c. Diet style needs data (`data/ingredient_groups.json`, new)

The catalog has no diet tags. Tag each of the 62 ingredients with a `group`:
`poultry`, `beef`, `pork`, `fish`, `shellfish`, `egg`, `dairy`, `plant`, `alcohol` or `other`.
- Review the tags by hand; keep the file small and explicit.
- Derive a recipe's diet compliance from its ingredients:
  - vegetarian: no meat, fish or shellfish;
  - vegan: also no egg or dairy;
  - pescatarian: no poultry, beef or pork;
  - no_pork: no pork;
  - halal: no pork and no alcohol, labelled **"no pork or alcohol, not certified halal"**.
- Apply `diet_style` as a hard filter in `restriction_errors()`.
- `liked_proteins` and `liked_foods` are a **soft boost** in `retrieve()`'s score (+2 for a matching
  protein group; +2 for a liked-food token in the title).
- `dislikes`: map free text to catalog ingredients where an obvious match exists; those get a −3 score.
  Unmatched text stays as a note in the prompt. Never turn a dislike into an exclusion.

### 1d. Onboarding UI (PNG 01–07)

Route `#/welcome`. Show it on first open when `onboarded_at` is null and no plan exists. Existing users
see a one-time "Set up your profile" card on Today instead of a forced flow.

- **Seven screens:** welcome, about you, goal (with pace), training, likes, avoid, result.
- **Progress dots** for steps 1–6, plus a back arrow.
- **Units toggle after each field:** `ft·in | cm` and `lb | kg`. The choice is saved to `units`.
- **Age and sex** each have "Prefer not to say". The note says the average is used.
- **Required:** about you (height and weight), goal and training. Likes and avoid are skippable. The
  footer has a **short grey Skip** and a **wide green Continue** in one row; required pages show only
  Continue.
- **Chips plus "Add your own"** on likes, allergies and dislikes. Typed entries show as dashed mint
  chips with ×. A typed allergy that doesn't map to the 9 allergen enums is stored in
  `excluded_ingredients` when it matches a catalog ingredient; otherwise ask the user to pick the
  closest allergen. Never silently drop it.
- **Health check** on the avoid page; "None of these" is the default.
- **Result screen:** two target cards, "How Avo worked this out" from `explanation`, the not-medical-advice
  line, and the buttons **Adjust** (opens the targets popup in manual mode) and **Looks good** (saves with
  `targets_mode: 'auto'`, sets `onboarded_at`, goes to Week to plan).

**Tests:**
- the formula cases, including the skipped-input defaults and the deficit cap;
- the BMR floor;
- health flags → no deficit;
- age < 18 → no deficit;
- old profiles load;
- auto mode ignores client target numbers;
- diet filters exclude the right recipes;
- dislikes never exclude.

---

## Stage 2: Me as a profile page + popup editors (PNG 08, 09)

Replace the edit-form Me page with a read-first profile:
- **Header:** "YOUR PROFILE / Me", the units toggle, and a settings button.
- **Hero card:** avatar with a "Day N" badge (days since `onboarded_at`), name, stat chips (📏 height,
  ⚖️ weight, 🎂 age; show "—" when skipped), and pills for goal, training frequency and "✨ Auto targets".
  The last pill reads "✏️ Manual targets" in manual mode.
- **Daily targets, two cards in one row:**
  - each card has a label and days per week; the kcal range, large; a slim 0–3,000 kcal bar marking the
    range; and a protein ring with "145 g protein · N% kcal";
  - training is green and rest is purple;
  - a footer shows the Auto/Manual note and "+N kcal on training days".
- **Weekly rhythm:** 7 day chips. Training days are solid with 🏋️; rest days are dashed with 🌙. Tapping
  a day toggles it; that save goes through `PUT /api/profile`. In auto mode, the targets recompute.
- **Likes and avoid:**
  - likes are mint stickers;
  - allergies are coral solid chips, under "Allergies are never planned";
  - dislikes are dashed grey chips.
- **Budget and time:** two mini cards: the weekly budget with its per-day value, and the cook time limit.
- **My dishes:** see stage 5. Until then, show an empty state with "+ Add".
- **Every Edit opens a centred popup modal,** not a bottom sheet:
  - dimmed backdrop, thick outline, ✕;
  - grey Cancel and green Save;
  - the modals reuse the onboarding components.

  The targets modal has an Auto/Manual toggle (PNG 09). Switching to Manual keeps the current numbers
  editable and shows "Auto suggests …". Changing weight or goal in auto mode recomputes the targets; in
  manual mode it shows a suggestion banner instead.
- Saving profile settings never edits the current week's saved plan. Keep the existing note that new
  targets apply to the next plan.

**Tests:** units round-trip without drift; the 409 handling still works; toggling a training day
recomputes auto targets.

---

## Stage 3: Scan card fixes + "Other food" shelf

**Problem.** In a real scan on 2026-12-07, "Red peppers", "Green onions" and "Dairy drink" came back grey
("Not in our recipes") with no way to act on them. The catalog has `bell_pepper_chopped`,
`green_bell_pepper`, `onion_chopped`, `onion_medium` and `lowfat_milk`. The vision prompt's strict
identity-and-state rule is correct, but it leaves the user stuck.

**Backend**
- For each `ingredient_id: null` item from `POST /api/pantry/recognize`, add
  `suggestions: [{ingredient_id, name, unit}]`: the top 3 by deterministic name similarity (token overlap
  plus a small synonym map: pepper↔bell pepper, scallion/green onion↔onion, milk drink↔milk). This is
  code, not the model. The strict `ingredient_id` rule stays.
- `PantryOther` items live in `profile['pantry_other']`, defaulting to `[]`. Fields:
  - `id`;
  - `name`, 1–80 characters;
  - `quantity`;
  - `unit`: count, g, oz, cup, ml, pack, bottle or box;
  - optional `nutrition_per_unit {kcal, protein_g, carbs_g, fat_g}`, `source` and `label_note`.
- `GET /api/pantry` and `PUT /api/pantry` carry `pantry_other`, versioned.

**Frontend**
- **Scan card:** every name can be edited. Grey rows get three actions:
  - **Match**: suggestion chips that turn the row into a catalog row;
  - **Keep as other food**: amount and unit, saved to `pantry_other`;
  - **Ignore**.

  The save button counts both kinds.
- **Kitchen:** a new zone, **"Other food"**, under the Pantry shelf. Each tile shows 🍽️, the name, the
  amount, and "kcal unknown" until nutrition is set. Tap a tile to edit or delete it.
- **Add manually:** a toggle, "Not in the list? Add as other food".

**Tests:**
- suggestions are deterministic and number at most 3;
- `pantry_other` round-trips;
- old profiles load;
- a mixed save writes both kinds.

---

## Stage 4: Nutrition lookup service

- New module `app/nutrition_lookup.py` with `lookup(query, amount_hint=None) -> list[Match]`.
- **Source:** the USDA FoodData Central search API (`https://api.nal.usda.gov/fdc/v1/foods/search`).
  - The key goes in `.env` as `FDC_API_KEY`.
  - Check the current rate limits and terms before relying on them; they are still unverified.
  - Return up to 5 matches: `fdc_id`, description, serving size and unit, and kcal, protein, carbs and fat
    per serving and per 100 g.
- **Cache:** a SQLite table `nutrition_cache`, keyed by the normalized query. Repeat lookups work offline
  and save rate limit.
- **No key, or an API failure:** return `[]`; the caller falls back to an estimate. Never crash.
- **Package labels:** a photo of a nutrition label may be read by the vision model into structured values
  (kcal, protein, carbs, fat, serving size). This is `source: "label"`, and the user still confirms the
  numbers.
- Tests use a fake HTTP client. Never call the live API in tests.

---

## Stage 5: My dishes (PNG 10, 11)

### 5a. Add and check

- **Entry points:** Me → My dishes → "+ Add", and Kitchen.
- **Form (PNG 10):**
  - dish name;
  - "Makes N servings";
  - meal types (chips for breakfast, lunch and dinner);
  - ingredient rows (name, quantity, unit, ×), typed freely or picked from the catalog; free text such as
    "a splash of soy sauce" is accepted;
  - optional steps and photo;
  - **Estimate nutrition**.
- **Pipeline:**
  1. The model parses each row into `{name, quantity, unit}` and matches it to a catalog ingredient
     where one exists.
  2. Otherwise, `nutrition_lookup`.
  3. Otherwise, a model estimate with a range.
  4. **Totals are summed in code.** Allergen check: derive the allergens from the matched ingredients.
     If any is one of the user's allergens, block saving and show which line. For unmatched lines, the
     model may flag likely allergens, which the user must confirm.
- **Check numbers (PNG 11):**
  - Avo's note ("4 of 5 lines came from reviewed data …");
  - kcal, protein, carbs and fat per serving;
  - the whole-dish lines, each with kcal and a source chip (Catalog, USDA or Estimate);
  - the toggle **"⭐ Prioritize in my meal plans"**, on by default;
  - **Edit** and **Save to My dishes**.
- **Storage:** a `user_recipes` table: id, name, servings, meal types, ingredient lines (each with
  source and ref), nutrition per serving, a `has_estimate` flag, allergens, `prioritized`, timestamps.
  Endpoints: `POST /api/user-recipes/preview` (no write), plus `POST`, `GET`, `PUT` and `DELETE` on
  `/api/user-recipes`.
- **Me → My dishes cards:**
  - an emoji tile, the name, and kcal and protein per serving;
  - a "≈ estimate" badge when the dish has estimated lines;
  - a "⭐ First pick" badge;
  - a bar for the share of daily protein.

### 5b. User dishes in plans (prioritized)

- Merge user recipes into the catalog view used by `retrieve()`, `shortlist()`, `assess()`,
  `repair_portions` and swap options:
  - `id` is `user:<id>` and `source` is `'user'`;
  - nutrition per serving comes from the stored record;
  - ingredients are the catalog-matched lines only, for pantry deduction and groceries; non-catalog lines
    count toward nutrition but not toward groceries, and are noted on the meal page;
  - the portion range for user dishes is 0.5–2 servings, in 0.25 steps.
- **Priority:**
  - `prioritized` user dishes get a strong score boost in `retrieve()` (+5);
  - the planner prompt says to prefer them when they fit;
  - they are **never forced**: if including one breaks targets or the budget, it's dropped by the normal
    checks.
- If a plan contains any `has_estimate` dish, Week shows "N meals use estimated nutrition".
- User dishes take part in the ranked change-meal list (5d).

### 5d. Ranked change-meal list (PNG 12, 13). Replaces the v0 "3 options" swap sheet

The list is opened from the meal detail's **Swap** button, and from stage 6's adjustment card.

**Added 2026-12-07 (Xinyue): change future meals from Week.** On a saved week, every meal in Week's day
list is tappable and opens that day's meal detail, so Swap and the ranked list work for any day from
today on, not only today. Past days stay read-only. Logged meals still can't be swapped. The rules don't
change: every change is a proposal the user confirms, and `date` in `replace-options` / `replace-meal`
is the chosen day. Regenerating a whole saved week is not in scope.

**Backend:** `POST /api/proposals/replace-options` returns **every** eligible option, ranked, not just
the top 3. Input: `{date, meal, plan_version, timezone, query?, filter?}`.

- **Candidates:** all standalone catalog recipes plus user dishes tagged for that meal slot.
  - Allergens are excluded entirely; they are never listed.
  - Diet-style violations are excluded entirely.
  - The current recipe is excluded.
- For each candidate, pick the **best servings** within its reviewed range (catalog policy, or 0.5–2 for
  user dishes). Use the same scoring as `replace-meal`, with today's logged meals counted as eaten and the
  other unlogged meals as planned.
- **Fit status** for the day after the swap:
  - `fits`: kcal is inside `[kcal_min, kcal_max]` and protein is at least `protein_min`;
  - `over`: kcal is above `kcal_max`. Return `over_kcal`;
  - `under`: kcal is below `kcal_min`, and/or protein is short. Return `under_kcal` and `protein_short`.

  Also return `disliked: [names]` when the dish contains a disliked food.
- **Groups and order:**
  1. **Your dishes that fit.** The first one is tagged `recommended`.
  2. **Other dishes that fit.**
  3. **Over or under target**, which also takes any disliked dishes, whatever their fit.

  Within a group, sort by distance from the remaining-kcal midpoint, then protein surplus, then pantry
  coverage (descending), then cost.
- **Each option returns:**
  - `recipe_id`, `title`, `source` (`catalog` or `user`), `servings`;
  - `kcal` and `protein_g` for the meal;
  - `day_kcal` and `day_protein_g` after the swap;
  - `status`, `over_kcal`, `under_kcal`, `protein_short`, `disliked`;
  - `minutes`, `pantry_coverage` (`{have, total}`), `estimated_purchase_cost`, `has_estimate`.
- **The response also returns:** `window: {kcal_min, kcal_max, protein_min}` for this meal (the day
  target minus eaten and other planned meals), `eaten: {kcal, protein_g}`, and `day_target`.
- **Query and filter:**
  - `query` matches the title or ingredient names, case-insensitive;
  - `filter` is one of `mine`, `quick` (≤ 20 min) or `on_shelf` (pantry coverage ≥ 75%).
- It persists nothing.

**Saving:**
- An option that fits: call `replace-meal` with `recipe_id`, then approve, as today.
- An option that is over or under: the user may still choose it. Add `accept_off_target: true` to
  `replace-meal`. The proposal is created with `assessment.passed == false` plus `user_accepted: true` and
  the reason. `approve` allows it **only** when every violation is a calorie or protein violation for that
  single day. Allergen, diet, budget and data violations still block. Record it in the plan
  (`off_target_days`) so Week can show "Off target by your choice". Never auto-generate such a proposal;
  it only exists when the user picks it.

**Frontend (PNG 12, 13):**
- **Bottom sheet**, one screen tall.
- **Fixed top:**
  - title "Change dinner", and Cancel;
  - a **search box** ("Search dishes or ingredients"), debounced at 250 ms;
  - filter chips: All, ⭐ My dishes, ⏱ ≤ 20 min, 🧺 On shelf.
- **Scrollable middle:**
  - three collapsible groups, each showing 3 cards, then "Show N more ▾";
  - groups 1 and 2 start open; group 3 starts open only when groups 1 and 2 are empty, otherwise
    collapsed;
  - group 3 cards are dimmed;
  - the list ends with "💬 None of these? Tell Avo what you feel like ›", which opens Ask Avo with the
    meal context chip.
- **Card:**
  - title, plus a "⭐ Your dish" badge where it applies;
  - "× servings · kcal · protein";
  - tags:
    - green "✓ Recommended" or "✓ Fits";
    - red "▲ Over by N kcal";
    - amber "▼ Under by N kcal" or "Protein short N g";
    - grey "You dislike X";
  - small chips: pantry coverage, buy cost, minutes;
  - the emoji tile on the right.

  The selected card gets a green outline and a ✓.
- **Fixed footer (small but clear), updated live on selection:**
  1. "Today **2,205** kcal · target 2,170–2,470", with a status chip: green "✓ In range" or red "▲ 60 over".
     When under, show an amber "▼ 120 under".
  2. A 10 px bar on a 0–3,000 kcal scale (or 120% of `kcal_max` when higher):
     - eaten is dark green;
     - this meal is light green;
     - the part beyond `kcal_max` is red;
     - the target range is a dashed green box.
  3. A legend on the left (eaten · this meal · target), and "Protein N / M g ✓" (or "✗ short N g") on
     the right.
  4. The button:
     - **Confirm & save** (green) for a fitting option;
     - **Save anyway · N kcal over** (or "N kcal under"), red outline, for an off-target option.

     No warning box and no lecture.
- The default selection is the first option in group 1 or, failing that, group 2. If both are empty,
  nothing is preselected and the footer shows the current meal's numbers.

**Tests:**
- allergens and diet violations never appear;
- groups are ordered: own fits, then other fits, then off-target;
- each option's servings match what `replace-meal` creates;
- the window maths with logged meals;
- `accept_off_target` saves only calorie or protein deviations, while allergen, budget and diet violations
  still block;
- search and filters;
- no proposal is ever created for an off-target option unless the user chose it.

### 5c. Custom dish via chat (today only)

- In chat: "I want tomato egg stir-fry tonight".
  1. If a close catalog recipe or user dish exists, offer it first ("We have *HowToCook tomato egg rice*
     — use that?").
  2. Otherwise, ask at most 2 portion questions and run the 5a pipeline.
  3. Return a **custom dish card**: the lines with sources, the per-serving numbers, Friday's total
     after it, and **Put in today's dinner** and **Also save to My dishes**.
- Confirming creates a proposal of kind `custom_meal`, through approve. The plan meal stores
  `recipe_id: "user:<id>"`. The record is saved to `user_recipes` with `prioritized: false` unless the user
  chose to save it.
- **Chat:** extend `ChatIntent.action` with `"custom_dish"` and add `dish_name`, plus an optional
  free-text `details`.

**Tests:**
- totals equal the sum of the lines;
- an allergen in a user dish blocks saving and planning;
- prioritized dishes appear in generated plans when feasible, and are dropped when infeasible;
- a custom meal shows on Today and in the meal detail;
- logging, undo and approve re-check the targets.

---

## Stage 6: Off-plan intake + remaining-meal adjustment

### Data

A new table, `extra_logs`. Its row:

```
{id, date, timezone, name, amount, unit,
 nutrition: {kcal, protein_g, carbs_g, fat_g},
 kcal_low, kcal_high,                       # equal to kcal unless source == estimate
 source: "database"|"label"|"estimate"|"user_recipe", source_ref,
 pantry_other_id, pantry_used, logged_at}
```

Only today can be written (409 otherwise). Bump `activity_state.revision`.

### Endpoints

- **`POST /api/extra-logs/preview`**, with `{text?, name?, amount?, unit?, date, timezone}`, returns a
  draft and writes nothing:
  - the candidates and the chosen match;
  - the nutrition, source and range;
  - the matching `pantry_other` item, if any;
  - or `needs: [...]`, at most 2 questions.
- **`POST /api/extra-logs`** saves a confirmed draft and deducts `pantry_other` in the same transaction.
- **`DELETE /api/extra-logs/{id}`** undoes it and restores the pantry.
- **`GET /api/today`** gains `extras: [...]`:
  - `eaten` and `projected` **include** extras;
  - `eaten_extras` is a separate total.

### Chat

- `ChatIntent.action` gains `"log_extra"`, with `food_name`, `amount` and `wants_adjust`. The prompt:
  `log_extra` is for food the user ate, or will eat, that is not a planned meal. It never changes targets.
- If the input is vague → clarify, with at most 2 questions. Otherwise, return a **log card**:
  - the name and amount;
  - "≈ 300–380 kcal · estimate", or "250 kcal · USDA";
  - a "Take 1 from your kitchen" checkbox when a `pantry_other` item matched;
  - **Log to today** and **Edit**.

### Remaining-meal adjustment (reuse, don't rebuild)

- After an extra is logged, if today's projection leaves the target range, run the existing
  `adjustment(...)` and `projected_assessment(...)` in `app/checkins.py`, with the extras counted as
  eaten. Only unlogged meals may change.
- The proposal kind is `extra_adjust` (or `day_adjust` with `trigger: "extra"`), through the normal
  approve.
- Rule 4 is strict. If no adjustment keeps the minimums, create no proposal and say: "Your remaining
  meals can't be adjusted without going below your minimum — your menu stays as is."
- Avo's message: "Logged. You have about N kcal left today." Then either the adjustment card or nothing.
- The adjustment card has a secondary button, **"Pick dinner myself"**. It opens the ranked change-meal
  list (5d) for the next unlogged meal, with the extras already counted as eaten.

### Frontend

- **Today card:** an "Off-plan ≈ N kcal" legend item in a distinct colour; estimates use a dashed
  segment. Below the meals, an "Off-plan" list with each item's name, kcal or range, and Undo.
- **Kitchen:** the "Other food" tile shrinks when eaten.
- **Ask Avo:** a suggestion chip, "I had something off-plan".

### Tests

- extras change `eaten` and `projected`;
- undo restores the totals and the pantry;
- estimates store their range;
- no proposal goes below `kcal_min` or `protein_min`;
- no proposal is made when no adjustment is possible;
- chat never writes without the card;
- past dates and stale versions return 409.

---

## Stage 7 (later; ask first)

Weekly planning from **pantry items + other food + user dishes**, preferring what is already in the
kitchen and matching taste. This is the original product idea. Plan it separately after stages 1–6.

## 4. Definition of done (all stages)

1. **First launch:** onboarding → the result shows 2,170–2,470 / 1,730–2,030 / 145 g for the reference
   inputs → Looks good → Week. Skipping age or sex shows the "average used" note. Ticking a health flag
   gives no deficit.
2. **Me:** the profile layout matches PNG 08. Every Edit opens a centred popup. Switching to manual keeps
   the numbers. Toggling a training day updates the auto targets.
3. **Diet style:** vegetarian never gets meat or fish in generated plans. A disliked food is avoided when
   alternatives exist.
4. **Scan:** a red pepper can be matched to "Bell pepper". Beer can be kept as other food. Both show in
   Kitchen.
5. **My dishes:** adding "Tomato egg stir-fry" (4 eggs, 3 tomatoes, 1 tbsp oil, 1 tsp sugar, 1 scallion,
   makes 2) gives about 247 kcal a serving, with source chips. It's saved as First pick and appears in the
   next generated plan when it fits. A dish containing the user's allergen can't be saved.
6. **Change meal:** with breakfast and lunch logged, Swap on dinner opens the ranked list. Your fitting
   dishes come first, then other fits, then off-target ones in red or amber. Search and filters work. The
   footer bar and number update when you tap a card. Picking an over-target dish switches the button to
   "Save anyway · N kcal over", and saving works. An allergen dish never shows.
7. **Custom dish:** asking in chat for a dish not in the catalog → offered a close match first → decline
   → 2 questions → card → put in dinner → Today shows it with estimate labels.
8. **Off-plan:** "I had a medium boba milk tea, 30% sugar" → at most 2 questions → a labelled range →
   Log → Today shows "Off-plan ≈ …". The adjustment card appears only if the minimums hold.
9. **Safety:** tests prove the target floors, the deficit cap, the health-flag behaviour and the
   adjustment minimums. No skipped-meal suggestions. No judgmental copy.
10. All old and new tests pass. No console errors at a 390 px viewport. `docs/mobile-frontend.md` is
   updated: page map, endpoints and limits.

## 5. Metrics to log for validation

Add an `events` table or log lines for:
- onboarding completion rate, and the step where users drop off;
- the share of users who switch to manual targets;
- off-plan logs per user per week, and the share with `source = estimate`;
- the adjustment card confirm rate;
- scan rows matched, kept as other food, or ignored;
- user dishes added, and how often they're planned.

Assumptions to check with real users:
- **Onboarding takes under 90 seconds and most people finish it.** If not, cut questions.
- **Users log off-plan food at least weekly.** If not, the entry is too heavy; try photo-only logging.
- **Estimates for 10 common off-plan foods are within ±25% of their labels.** If not, prefer the label
  path for those foods.
- **Most adjustment cards are confirmed.** If most are dismissed, make adjustment opt-in.
- **Auto targets are accepted by most users.** If many switch to manual, revisit the formula factors.

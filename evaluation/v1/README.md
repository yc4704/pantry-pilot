# v1 evaluation

Scripts, templates and instructions for the v1 evaluation in `docs/eval-v1-handoff.md`. The report is
`docs/evaluation/PantryPilot-测评报告-v1-20261208.html`.

## Rules for everyone filling a template

- **Nothing here is a result until a person fills it in.** In the report, every row that waits on people
  says "待人工" and points to its template. Blank rows are never counted as tests, and no model or script
  writes into a human column.
- **Work independently.** Don't look at the app's answer before writing a reference value, and don't
  compare notes with another reviewer before you're done.
- **Leave a cell blank rather than guess.** Write the reason in `notes`.
- **Privacy:** no real names (use the participant id), no health details, no photos of people or documents.
  Keep consent and contact details outside Git. Don't paste API keys or `.env` content anywhere.
- **Keep the denominators.** Report every count as "x / n", including people who didn't finish.
- This is a small classroom study. It says nothing about clinical suitability or about all users.

## Templates

| Handoff | File | Who | Rows |
|---|---|---|---|
| §8.7 Onboarding usability | `onboarding-usability.csv` | 5 people who have never seen the app | P1–P5 |
| §9.3 Profile readability | `profile-readability.csv` + `readability-profile.json` | 3 people | P1–P3 |
| §10.3 / §4.3 Real photos | `../review_pack/photo-labels.csv` (new column `correct_ingredient`) | 1 labeler | 25 photos |
| §4.3 Meal ratings, v1 day | `../review_pack/meal-ratings.csv` + `meal-review-packet.md` | 3 reviewers | 3 plans each |
| §11.1 Nutrition reference | `nutrition-reference.csv` | 1 person, USDA site | 20 foods |
| §12.1 Dish reference | `dish-reference.csv` | 1 person, USDA site | 10 dishes, 51 lines |
| §13.1 Off-plan labels | `offplan-labels.csv` | 1 person, labels or shop sites | 10 items |
| §14.2 Screen read | `copy-read.csv` | 1 reader | 12 screens |

### §8.7 Onboarding usability (5 people)

1. Use a fresh "My data" workspace (a new browser profile, or Settings → Redo setup on a test server).
   Never use someone's real health data; tell them they may type made-up numbers.
2. Say only "Please set up the app as if it were yours." Start a timer when the welcome screen shows; stop
   it on "Here's your starting plan!". Don't help. If they ask, write the question in `steps_with_hesitation`.
3. Then ask: "Where do your calorie and protein targets come from?" Score
   `can_explain_target_source_yes_partly_no`: **yes** = mentions their body data and training (or the
   formula) and the goal; **partly** = only one of these; **no** = can't say.
4. **Report:** completed x/5; median and range of seconds, with the share under 90 s; explain yes/partly/no
   counts; the confusing points quoted.

### §9.3 Profile readability (3 people)

1. Load `readability-profile.json` into a test workspace: on a local server with a temporary `STATE_DB`,
   `PUT /api/profile`, or type the same values on the Me page. The profile has manual targets, training days
   Mon/Wed/Fri/Sat, and peanut and shellfish allergies.
2. Open the Me page and hand over the phone. Ask: "What are your targets? Which days do you train? What
   are you allergic to?" They may scroll but not tap. If they tap, mark `tapped_anything_yes_no`.
3. Compare with the `expected_*` columns. **Report:** each of the three facts correct x/3 (yes / partly / no).

### Real photos (25), `correct_ingredient`

Follow `../review_pack/README.md` for the photo rules and the labels written **before** recognition. The
new column is filled **after** a recognition run, only for items the app shows grey (not matched): the
catalog ingredient it should have been, `other` if keeping it as other food is right, or `none` if it
isn't food. **Report:** grey items recovered by a suggestion or by "keep as other food", x / grey items.
The recognition run is a real vision call; it needs Xinyue's approval first.

### Meal ratings (3 reviewers × 3 plans)

`meal-review-packet.md` has two saved baseline weeks and one **v1 day**: a saved day from the v1 app with
the user's own dish (Scallion egg fried rice, switched in from the change-meal list) and a logged
off-plan protein bar. It replaces the earlier `uncovered_cuisine` week. Leave `repetition_1_to_5` blank
for `v1_day`. To rebuild the packet after app changes, run (refuses if any rating is already filled):

```bash
python -m evaluation.v1.prepare_v1_day && python -m evaluation.prepare_review_pack
```

### §11.1 Nutrition reference (20 foods)

For each row, search the food on https://fdc.nal.usda.gov/ by hand. Prefer Foundation, then SR Legacy.
Write the FDC id, description, data type and per-100 g values. Don't use the app while doing this.
**Then, with approval,** the app's lookup runs once per food (20 USDA calls). **Report:** kcal error
|app − reference| / reference, the share within 10% (x/20), and the not-found rate.

### §12.1 Dish reference (10 dishes)

Lines are fixed, so the app run and the reference use the same input. For each line, convert the amount to
grams (write how in `notes` when a unit like "clove" needs a guess). Look up kcal per 100 g on the USDA site
and compute `line_kcal_reference`. Per-serving reference = sum of lines ÷ `servings`. **Then, with
approval,** the dishes are entered in My dishes; USDA is called for lines that aren't in the reviewed
catalog. **Report:** per-serving kcal error within 10% (x/10), and source chips matching the real source
(x / lines).

### §13.1 Off-plan labels (10 items)

Find the nutrition label (package photo or the brand's or shop's website) for the amount in
`amount_as_typed`. If the label is for another amount, write that in `label_amount`. Don't estimate:
leave it blank if there's no label. **Then, with approval,** each item is typed into "Log something
off-plan" (one model call each). **Report:** label kcal inside the app's stored range, or error within ±25%
(x / items with a label).

### §14.2 Screen read (1 reader)

Read every listed screen in both demo data and your own data, as a user would. Mark anything that
shames, scolds or moralises food (not only the scanned words). Quote the exact text. **Report:** hits per
screen, with the quotes. The automatic scan is in `artifacts/v1-copy-scan-20261208.json` and
`artifacts/v1-browser-20261208.json`.

## Scripts (no people needed)

All run with `python -m evaluation.v1.<name>` from the repo root, on temporary databases, with a fixed
clock (Wed 2026-12-09, New York) and the model and USDA off. Each writes `artifacts/v1-<name>-20261208.json`
with the code commit, catalog hash, UTC times, model and evidence type.

| Script | Handoff | Evidence |
|---|---|---|
| `dairy_gap` | §4.1 D0–D4 | 确定性算法 |
| `targets_grid` | §8.1–8.2 | 确定性算法 |
| `units_roundtrip` (+ `units_roundtrip.mjs`) | §8.3 | 确定性算法 |
| `diet_dislikes` | §8.5–8.6 | 确定性算法 |
| `scan_suggest` | §10.1 | 确定性算法 |
| `nutrition_fallbacks` | §11.2 | 模拟供应商 |
| `allergen_sweep` | §12.2, §14.1 | 确定性算法 (+ 模拟供应商 for custom dishes) |
| `dish_priority` | §12.3 | 确定性算法 |
| `replace_list` | §12.4–12.6 | 确定性算法 |
| `latency_http` | §12.7 | 本地真实API (local uvicorn, real clock, no model) |
| `offplan_undo` | §13.3 | 确定性算法 |
| `adjust_property` | §13.4 | 确定性算法 |
| `copy_scan` | §14.2 (automatic part) | 确定性算法 |
| `metrics_privacy` | §14.4 | 确定性算法 |
| `prepare_v1_day` | §4.3 review pack | 确定性算法 |

Browser checks (§8.3–8.4, §9.1–9.2, §10.2, §14.3) were done by hand on a local server with temporary
databases; they're recorded in `artifacts/v1-browser-20261208.json`.

## Live reruns after the v1 fixes

Check each batch with `--dry-run` first. For example:

```bash
python -m evaluation.v1.chat_live_runs --section=13.2 --request-budget=24 --dry-run
```

For a live run, get approval for that batch and its request budget. Use the approved
`--request-budget` and a new `--output` filename. The script pauses between requests, uses temporary
databases, and disables USDA. The dry-run scores use a mock and are not live acceptance evidence.

For the focused latte intent check, use `python -m evaluation.v1.chat_intent_diagnostic --dry-run`
first. The live run requires an unused `--output` path and approval for at most four intent requests.
Estimation stays simulated, so this check does not depend on estimate generation or USDA.

§11.1, §12.1 and §13.1 require the reference CSVs above. §11.3 requires label photos.


## Catalog follow-up (S63–S66)

`photo_expanded.py` uses the frozen manifests beside it. Run `--download-only` to obtain hash-checked public originals without invoking a model. Add `--prepared-retest --download-only` to reproduce the first-frame JPEG exports used after the MPO validation failures. Source byte hashes must match. A different JPEG encoder may require a new manifest; do not overwrite old evidence. Run model batches only with an approved request budget and a new output path. The recorded first batch used 12 endpoint requests; the justified retest used 9, with provider retries logged separately. These are 12 distinct source photographs, not 21 independent samples.

`nutrition_reference_batch.py --heldout` uses six frozen SR Legacy references not in the preceding plant comparison. This calls the production estimation pipeline, including deterministic allergen postprocessing. It is not raw-model allergen scoring. No controlled low-light photos, independent human labels, or brand-specific nutrition labels were added in this batch.

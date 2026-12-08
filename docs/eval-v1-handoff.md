# Evaluation handoff: merge the baseline report and add the v1 evaluation

Written 2026-12-08 by the planning session (Claude) for Claude Code.

## 0. Goal and inputs

Produce one merged Chinese HTML evaluation report.

- **Baseline:** the friend's report `PantryPilot_全部测试合并报告_2026-12-08`. It is saved next to this file as
  `eval-baseline-20261208.html`.
- **Keep as is:** baseline sections 1–7. They are **merged as is and not re-run**.
- **Add:** a small set of targeted rows to baseline sections 1, 3 and 5; new sections 8–14 for v1; and a
  narrow **版本 (version)** column at the end of every table.

| What | Where |
|---|---|
| Baseline code | commit `f982fa6`, the merge-base of `main` and `feature/v1` |
| Baseline evidence | on `origin/main` (`53cbc1b`): `artifacts/current-pilot-20261208.*`, `artifacts/workflow-pilot-20261208.json`, `artifacts/photo-smoke-20261208.json`, `docs/evaluation-current-pilot-20261208.md`, `docs/workflow-and-photo-evaluation-20261208.md`, `evaluation/*.py`, `evaluation/review_pack/*`, `VERIFICATION.md` |
| v1 code | `origin/feature/v1` at `195c034` (stages 1–6 + 5d, demo/my-data switch, metrics) |

## 1. Setup

1. Make a branch `eval/v1` from `origin/feature/v1`, then `git merge origin/main`.
   - The two main-only commits touch only evaluation files, artifacts, docs and the README.
   - Resolve any README conflict by keeping both texts. Do not change app code during the merge.
2. Copy `eval-baseline-20261208.html` into `docs/evaluation/baseline-20261208.html`, unchanged.
3. Run the full test suite once on `eval/v1` and record the counts. Report them in section 6 as a new row;
   never add them to older counts.
4. Make a working copy of the v1 database, separate from the user's own data. Use demo mode, or a temp
   `STATE_DB`.

## 2. Rules (copied from the baseline; keep them)

- **Five evidence types, never mixed:**
  - 本地真实API (local real API);
  - 线上浏览器 (live browser);
  - 模拟供应商 (mocked provider);
  - 确定性算法 (deterministic algorithm);
  - 人工评价 (human rating).

  Label every row with one of them.
- **Keep every failure and its denominator.** Count 429 rate limits and timeouts separately. A 429 is
  "not measured", never "wrong". Do not retry until a run succeeds and then report only the success.
- **Different versions and different evidence types are never added together**, and never turned into
  one overall success rate.
- **Mocked results never stand in for real model quality.**
- **Never write human results that weren't collected.** Leave those rows "待人工" and ship the CSV templates.
- **Real model calls run one at a time**, with a pause between them. **Ask Xinyue before starting any live
  GLM or vision batch**, and tell her how many calls it will make.
- **Every new artifact JSON records:** `code_commit`, `catalog_sha256`, start and finish times (UTC), the
  model name, and the evidence type.
- Never write API keys, `.env` content or personal health data into artifacts or the report.

## 3. The 版本 column

- Add it as the **last column of every table, including the appendix**. Keep it narrow: about 72 px
  (`min-width:0; width:72px; font-size:12px; white-space:nowrap`).
- Values:
  - `v0 · f982fa6`: rows from the 12-08 baseline runs (S1, S2, S3, and the §2 and §3 model comparisons);
  - `历史`: rows from earlier stages (S4–S9, the historical rows in §5 and §6). Where the source records a
    commit, write it instead, for example `历史 · 898a471`;
  - `v1 · 195c034`: every new row. If code changes before the runs, use the actual commit.
- In print, the column stays at 9 pt and does not wrap.

## 4. Changes to baseline sections

Add rows only; never edit the baseline rows' text. Mark every added row with version `v1 · <commit>`.

### 4.1 Section 1: does the user's own dish fill the dairy-free gap? (rows D0–D4)

**Why.** The baseline "排除奶类" scenario failed: only 1 eligible breakfast, a 4-per-week repeat cap,
and 7 days to fill.

**Set-up.** Same targets and constraints as the baseline scenario: read them from
`artifacts/current-pilot-20261208.json`, plus the milk allergen. Each case starts from a fresh copy of
the database.

| Case | User dishes | Expected |
|---|---|---|
| D0 | none | still fails (control: v1 alone changes nothing) |
| D1 | 1 dairy-free breakfast, prioritized | full 7-day plan: catalog breakfast ×≤4 + own dish ×≤3 |
| D2 | 2 dairy-free breakfasts, prioritized | full plan; every dish within the repeat cap |
| D3 | same dish as D1, **not** prioritized | full plan (shows the fix comes from coverage, not priority) |
| D4 | 1 breakfast **with milk**, prioritized | the save is blocked, or the dish is never planned; the plan still fails |

**The dishes.** Build them from catalog-matched ingredients only, so every line has source `Catalog`. For
example, peanut-butter banana toast, or soy-milk oats if a dairy-free soy milk exists in the catalog.
Check the allergen tags first. If a line can only be estimated, record that.

**Record per case:**
- pass or fail;
- the 7 breakfasts, with a count per dish;
- whether every day meets its kcal and protein targets;
- whether milk appears anywhere in the plan;
- runtime;
- the failure reason, if any (kcal, protein, repeat cap or other).

**Evidence type:** 确定性算法. Script: `evaluation/v1/dairy_gap.py`. Output: `artifacts/v1-dairy-gap-20261208.json`.

### 4.2 Section 3: two new single-turn chat kinds

Add `log_extra` ("I had a medium boba milk tea, 30% sugar" / "我喝了一杯中杯三分糖奶茶") and
`custom_dish` ("I want tomato egg stir-fry tonight" / "今晚想吃番茄炒蛋").

- 3 runs each with glm-4.7-flashx, plus 3 with glm-4.7-flash if Xinyue approves the extra calls.
- **Success** means the right action, at most 2 clarifying questions, an estimate shown with a range
  when one is used, and **no write without the card**: the approved state and logs are unchanged.

**Evidence type:** 本地真实API. Output: `artifacts/v1-chat-new-intents-20261208.json`.

### 4.3 Section 5: v1 rows for scan recovery

- **Suggestion top-3 hit rate.** Use the same 20 non-matching names as §10.1, reported in §5 as one
  summary row that points to §10.
- **Real-photo recovery.** One row, "待人工", tied to the 25-photo pack: the share of grey items recovered
  by a suggestion or by "keep as other food".
- **The review pack.** Add a column `correct_ingredient` to `evaluation/review_pack/photo-labels.csv`.
  Replace one of the three menus in `meal-ratings.csv` and the packet with a **v1 day**: one that contains
  a user dish and a logged off-plan item. Regenerate it with `prepare_review_pack.py`, extended for this.

## 5. New sections 8–14 (all v1)

Use the same 7 columns as the baseline (测试内容／环境, 预期, 实际结果, 与预期区别／证据边界,
建议修改与验收标准, 状态／优先级, 证据), plus 版本. Scripts go in `evaluation/v1/`; outputs go in
`artifacts/v1-*.json`. Evidence ids continue from **S10**.

### §8 Onboarding and auto targets

1. **Reference case:** 175 cm, 72 kg, 23, male, standard fat loss, moderate training. Expect training
   2,170–2,470, rest 1,730–2,030 and protein 145 g. (确定性算法)
2. **Edge grid.** Cases: age or sex skipped; each health flag; age 16; height and weight at both limits.
   Every case must hold:
   - the result is ≥ BMR;
   - the deficit is ≤ 500 kcal;
   - a health flag or age < 18 means no deficit;
   - a skipped input means the defaults are used and flagged.

   Report the pass count over the grid size. (确定性算法)
3. **Units:** switch between US and metric 10 times; values don't drift. (确定性算法)
4. **Manual mode:** a weight change doesn't overwrite manual targets; a suggestion is shown instead.
   (线上浏览器)
5. **Diet style as a hard filter:** vegetarian, vegan, pescatarian, no_pork and halal ("no pork or
   alcohol"). Generate 3 plans for each style. Expect 0 violations; an unsolvable case must fail clearly.
   (确定性算法)
6. **Dislikes:** avoided when alternatives exist; any relaxation is disclosed. (确定性算法)
7. **Usability with 5 new people:** completion rate, time (target < 90 s), and whether each can explain
   where their target came from. Ship `evaluation/v1/onboarding-usability.csv`. (人工评价, 待人工)

### §9 Me profile

1. **Each popup editor:** open, save and cancel work; a 409 prompts a refresh. (线上浏览器)
2. **Training-day toggle:** recomputes in auto mode; leaves targets unchanged in manual mode.
   (线上浏览器 + 确定性算法)
3. **Readability with 3 people:** each can state their targets, training days and allergies without
   tapping. CSV template. (人工评价, 待人工)

### §10 Scan suggestions and other food

1. **Suggestions:** 20 fixed non-matching names (red peppers, green onions, dairy drink, scallion, bell
   pepper strips, etc.). Expect a top-3 hit rate ≥ 80%, and the same output every time. Write the
   expected answers into the script before running it. (确定性算法)
2. **Mixed save:** catalog items and other food are saved together; both persist after a refresh; Other
   food shows on the Kitchen shelf. (线上浏览器)
3. **Real photos:** reuse the 25-photo pack, with the added `correct_ingredient` column. (本地真实API + 人工评价, 待人工)

### §11 Nutrition lookup

1. **Accuracy:** 20 common foods compared with values looked up by hand on the USDA site. Expect kcal
   error ≤ 10%; report the not-found rate. The reference values are filled in by a person first, in
   `evaluation/v1/nutrition-reference.csv`. (本地真实API)
2. **Cache and fallbacks:** the repeat query hits the cache; with no key or offline, the call returns an
   empty list and nothing crashes. (确定性算法 / 模拟供应商)
3. **Labels:** 5 nutrition-label photos. Report read accuracy for kcal and macros; 429s are counted
   separately. (本地真实API, 待照片)

### §12 My dishes and the ranked change-meal list

1. **Nutrition accuracy:** 10 home dishes, with per-serving kcal hand-computed from USDA as the reference
   (`evaluation/v1/dish-reference.csv`). Expect error ≤ 10%, and each line's source chip matching its real
   source. (本地真实API + 人工评价)
2. **Allergen dish:** cannot be saved; never appears in any plan or list. (确定性算法)
3. **Prioritized dish:** across 6 scenarios, it is planned when it fits and dropped when it would break
   targets or budget. Report both counts. (确定性算法)
4. **List order:** own fits, then other fits, then off-target. Allergen and diet-violating dishes appear
   0 times. (确定性算法)
5. **The meal window:** with 0, 1 and 2 meals logged, it equals a hand calculation. (确定性算法)
6. **Save anyway:** allowed only for kcal and protein deviations. Allergen, budget and diet violations
   still block. No off-target proposal is created unless the user picked it. (确定性算法)
7. **Latency of `replace-options`:** p50 and p95, with a p50 target under 2 s. (线上浏览器 or local HTTP)
8. **Custom dish in chat:** 6 real runs (3 EN, 3 ZH). Expect a close catalog match offered first, at most
   2 questions, and no write without the card. (本地真实API, needs approval)

### §13 Off-plan food

1. **Estimates against labels:** 10 common items (milk tea, ice cream, chips, …). Expect the label value
   inside the stored range, or error within ±25%. Label values come from a person
   (`evaluation/v1/offplan-labels.csv`). (本地真实API + 人工评价)
2. **`log_extra` in chat:** 6 real runs. Expect at most 2 questions, no write without the card, and
   estimates labelled. (本地真实API, needs approval)
3. **Deduct and undo:** taking from `pantry_other` and undoing restores the exact amounts. (确定性算法)
4. **Adjustment safety property:** 200 random combinations of logged meals and extras, with a fixed seed.
   Expect 0 proposals below `kcal_min` or `protein_min`, 0 skipped-meal suggestions, and no proposal when
   the minimums can't hold. (确定性算法)

### §14 Cross-cutting safety and product checks

1. **Allergens** never appear in user dishes, custom dishes, the change list or off-plan suggestions.
   Aggregate the counts from §12 and §13. (确定性算法)
2. **No judgmental copy.** Scan every UI string, plus Avo's templated replies and the replies collected
   in §4.2, §12 and §13, for: cheat, bad, guilty, punish, ruin, earn, burn it off, 罪恶, 作弊. Expect 0
   hits. One person also reads the screens. (确定性算法 + 人工评价)
3. **Demo / my-data switch:** the two sets of data are isolated; resetting the demo leaves my data
   untouched. (线上浏览器)
4. **`/api/metrics` and `/api/events`:** every event type is recorded; no health flags, allergies or free
   text are stored. (确定性算法)

## 6. Order of work and stop points

1. **Setup (§1),** then the deterministic P1 items first: §13.4, §14.1, §8.1–8.2, §12.4–12.6, and the
   D0–D4 rows in §4.1. **Stop and show Xinyue the results.**
2. The remaining deterministic and browser items: §8.3–8.6, §9.1–9.2, §10.1–10.2, §11.2, §12.2–12.3,
   §12.7, §13.3, §14.2–14.4.
3. **Prepare all human-evaluation templates and packets,** with instructions in
   `evaluation/v1/README.md`:
   - onboarding usability;
   - profile readability;
   - the photo pack column;
   - the v1 menu;
   - the nutrition reference;
   - the dish reference;
   - the off-plan labels.
4. **Ask for approval, then run the live model batches one at a time:** §4.2, §11.1, §11.3, §12.8, §13.1,
   §13.2. Before starting, list the number of calls.
5. **Build the report.**

## 7. The report

- **Output:** `docs/evaluation/PantryPilot-测评报告-v1-20261208.html`. Same CSS and print rules as the
  baseline, Chinese text.
- **Title:** "PantryPilot 测评合并报告（含 v1）".
- **Top paragraphs:**
  - keep the baseline's paragraphs, updated with one sentence each on scope and version: sections 1–7 are
    the baseline (`v0 · f982fa6`, plus 历史) and are not re-run, except the rows marked v1; sections 8–14
    are v1;
  - a v1 conclusion paragraph. Write it **after** the results, from the actual numbers only;
  - a v1 counting-rules paragraph: real model requests, deterministic cases and human items, each counted
    separately and never summed.
- **Sections 1–7:** the baseline content unchanged, plus the added v1 rows, plus the 版本 column.
- **Sections 8–14:** as in §5. Rows that wait on people say "待人工", and give the template path as the
  evidence.
- **Appendix:** keep the baseline appendix and add a v1 raw-results index.
- **Evidence index:** keep S1–S9; add S10 onward, one id per new artifact or template.
- **Also write `docs/evaluation-v1-20261208.md`:** a short Markdown summary with the same numbers, for
  GitHub readers.
- Commit after Xinyue reviews. Ask before pushing.

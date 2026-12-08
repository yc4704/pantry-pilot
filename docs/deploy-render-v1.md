# Deploy PantryPilot v1 to the existing Render service

**Audience:** the owner of the Render service `pantry-pilot-demo` and the AI assistant helping them.
**Goal:** keep the same link (`https://pantry-pilot-demo.onrender.com/mobile`) but serve branch **`feature/v1`**
instead of `feature/mobile-cloud-integration`.

Secrets (`ZHIPU_API_KEY`, `FDC_API_KEY`) are sent to the owner separately, not in this file.

---

## Rules for the AI assistant

1. **Never write a key or passcode** into chat replies, GitHub, commit messages, URLs, logs or screenshots.
   The human pastes secrets into Render's **Environment** page themselves. When you need to confirm a secret
   is set, only check that the variable exists, and never print its value.
2. **Do not create a new service, delete the service, or change the plan** (it stays **Free**). This guide only
   changes the branch and environment variables of the existing service.
3. **Keep one instance and one worker.** The app's model rate limits and SQLite files assume a single process.
4. **Ask the human before** each Deploy, and before changing anything not listed below.
5. A GitHub push is not proof of a deployment. Check the **Live** commit in Render's Events tab.

---

## What changes from the old deployment

| | Before | After |
|---|---|---|
| Branch | `feature/mobile-cloud-integration` | **`feature/v1`** |
| New env var | none | `DEMO_DB=/app/state/demo.db` |
| New env var | none | `FDC_API_KEY` (USDA FoodData Central key, a secret) |
| Everything else | same | same: `APP_ENV=cloud`, `MODEL_PROVIDER=glm`, `ZHIPU_API_KEY`, `DEMO_PASSCODE`, `SEED_DEMO=1`, `APP_TIMEZONE=America/New_York`, `PORT=8000`, `STATE_DB=/app/state/planner.db` |

New in v1: onboarding, My dishes, a ranked change-meal list, custom dishes from chat, off-plan food logging,
USDA nutrition lookup, usage metrics, and a **Demo data / My data** switch (Me → ⚙️ Settings). A new browser
lands in the demo, which is seeded automatically. "My data" starts empty and asks the setup questions.

| Follow-up release | Changes to verify |
|---|---|
| Existing local fixes awaiting deployment | Auto targets for large profiles no longer return 422. A day outside its targets leaves future meal swaps available. The planner avoids disliked foods when alternatives exist and flags any exception. Off-plan chat reads quantities spoken in words and asks at most twice. |
| New local fixes | Estimate allergen aliases use the nine supported labels. Truncated or empty estimates get one retry. Invalid chat intents ask for clarification. Chinese dish names can match the catalog. Named swaps explain rejected constraints. Point estimates display ranges. Static assets revalidate. Rest targets respect the BMR floor and new manual targets cap at 5,000 kcal. Profile dialogs close on version conflicts. Bag amounts and follow-up wording are handled. |
| Local catalog expansion | Eight new plant-based plates use weighed ingredients and archived USDA nutrient data. The deterministic dietary coverage check generated all 15 planned weeks with zero diet violations. |

The recommended application code for the next deployment is `3e37689`, which includes the
trailing-marker fix `216b9f3` and the plant catalog expansion. Its §13.2 final run showed calorie
ranges in 5 of 6 scheduled cases, with zero invalid estimates and one provider timeout.
The §12.8 passing run used `3fb72f3`, which includes the English named-dish fix `f181373`.
After the owner reviews the local candidate, record the approved `feature/v1` merge commit and
confirm the actual Live commit in Render Events.

---

## Steps

1. **Open the service.** Render dashboard → `pantry-pilot-demo`.
2. **Change the branch.** Settings → **Build & Deploy** → Branch → `feature/v1` → Save.
   If the service was created from a Blueprint, `render.yaml` on `feature/v1` already says `branch: feature/v1`.
   The dashboard setting is still what counts, so check it.
3. **Add environment variables.** Environment → Add:
   - `DEMO_DB` = `/app/state/demo.db` (plain value, not secret)
   - `FDC_API_KEY` = *the human pastes the USDA key here*

   Check that these already exist, and leave them unchanged: `ZHIPU_API_KEY`, `DEMO_PASSCODE`, `APP_ENV=cloud`,
   `MODEL_PROVIDER=glm`, `SEED_DEMO=1`, `APP_TIMEZONE`, `PORT=8000`, `STATE_DB=/app/state/planner.db`.
   Optional: `GLM_TEXT_MODEL` may be `glm-4.7-flash` (default) or `glm-4.7-flashx`; any other value stops the app.
4. **Deploy.** After the human confirms, choose Manual Deploy → **Deploy latest commit**. Saving env vars may
   start a deploy on its own; one deploy is enough.
5. **Wait for Live.** The build takes a few minutes. The health check path is `/health`. The Events tab should
   show the newest `feature/v1` commit as **Live**.

> The free plan wipes the disk on every deploy or restart. The demo data rebuilds itself; anything typed into
> "My data" on the server is lost. Say this to the human before deploying.

---

## Check it works

Run these from a terminal. `$PASS` is the team passcode, read from the Render Environment page into a shell
variable by the human. Never echo it.

```bash
curl -s https://pantry-pilot-demo.onrender.com/health
```
Expect HTTP 200. The first request after sleep can take about a minute.

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://pantry-pilot-demo.onrender.com/api/profile
```
Expect `401`: the passcode is required.

```bash
curl -s -H "Authorization: Bearer $PASS" https://pantry-pilot-demo.onrender.com/api/mode
```
Expect `{"mode":"demo","available":["personal","demo"]}`. If `available` is only `["personal"]`, `DEMO_DB` is missing.

```bash
curl -s -H "Authorization: Bearer $PASS" https://pantry-pilot-demo.onrender.com/api/model-status
```
Expect `"ready": true`. If it says `false`, `ZHIPU_API_KEY` is missing or wrong.

Then, in a phone-sized browser window at `/mobile`, after entering the passcode:

- [ ] Today shows a planned day with a purple **Demo** tag next to "Today".
- [ ] Me → ⚙️ → Data shows **🧪 Demo data / 🙋 My data**. Switching to My data opens the setup questions.
  Switching back shows the demo unchanged.
- [ ] Kitchen → Other food → search "banana" returns a **USDA FoodData Central** result. If it doesn't,
  `FDC_API_KEY` is missing.
- [ ] Today → "＋ Log something off-plan" → "1 banana" → Check shows a kcal range. Log, then **Undo**.
- [ ] In Ask Avo, log a bag of chips. Verify that the card shows a calorie range, uses at most two clarification
  questions, and waits for confirmation before logging. This calls GLM and can also call USDA.
- [ ] In a temporary demo session, set a dislike and generate a week. Verify the plan avoids that food where
  alternatives exist and identifies any exception in the draft. This can call GLM.
- [ ] In Ask Avo, enter “今晚想吃番茄炒蛋”. Verify it offers the matching catalog dish first when it is eligible
  and the meal is still editable. This calls GLM.
- [ ] In Ask Avo, enter “我中午想吃番茄炒蛋”. Verify that the catalog offer defaults to **Lunch**. Choose a
  different editable meal before tapping **Use that**, and verify that the review opens for the selected meal.
  This calls GLM. You can cancel the review without changing the saved plan.
- [ ] Ask Avo replies. "Avo is busy" means GLM is rate-limited (HTTP 429); wait and retry. This is not a deploy problem.
- [ ] In demo mode, Me → ⚙️ → **Reset demo data** puts the sample week back.

---

## Roll back

Settings → Build & Deploy → Branch → `feature/mobile-cloud-integration` → Save → Manual Deploy. The extra env
vars can stay; the old code ignores them.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Deploy fails at start with a passcode message | `DEMO_PASSCODE` is missing or under 16 characters |
| `/api/mode` lists only `personal` | `DEMO_DB` is not set |
| No USDA results; nutrition shows "estimate" | `FDC_API_KEY` is not set or invalid |
| Chat, scan or "Plan this week" fail with 503 | `ZHIPU_API_KEY` is not set or invalid |
| Chat says "Avo is busy" | BigModel rate limit (429); not a deploy problem |
| Old screens still show | Check the Live commit and the static asset response. Updated builds serve `Cache-Control: no-cache` on `/static/*`. |

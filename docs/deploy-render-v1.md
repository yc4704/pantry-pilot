# Deploy PantryPilot v1 to the existing Render service

**Audience:** the owner of the Render service `pantry-pilot-demo` and the AI assistant helping them.
**Goal:** release the approved update from **`feature/v1`** on the existing service at
`https://pantry-pilot-demo.onrender.com/mobile`.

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

## Release changes

| | Before | After |
|---|---|---|
| Branch | `feature/mobile-cloud-integration` | **`feature/v1`** |
| New env var | none | `DEMO_DB=/app/state/demo.db` |
| New env var | none | `FDC_API_KEY` (USDA FoodData Central key, a secret) |
| Everything else | same | same: `APP_ENV=cloud`, `MODEL_PROVIDER=glm`, `ZHIPU_API_KEY`, `DEMO_PASSCODE`, `SEED_DEMO=1`, `APP_TIMEZONE=America/New_York`, `PORT=8000`, `STATE_DB=/app/state/planner.db` |

New in v1: onboarding, My dishes, a ranked change-meal list, custom dishes from chat, off-plan food logging,
USDA nutrition lookup, usage metrics, and a **Demo data / My data** switch (Me → ⚙️ Settings). A new browser
lands in the demo, which is seeded automatically. "My data" starts empty and asks the setup questions.

**Stage 6 notes** (commit `b6a6023`, whose commit message has a title only):

- **Off-plan food logging.** On Today, "＋ Log something off-plan" opens a log sheet. In chat, "I had a latte"
  opens the same card. Nothing is written until the user confirms the card.
- **Where the numbers come from**, in this order: one of your dishes, labelled "Other food" in your kitchen,
  catalog or USDA data, then an Avo estimate shown as a range. Range checks use the middle value.
- **At most two questions.** If the amount or food is unclear, the card asks, but never more than twice.
- **Kitchen and undo.** Logging an "Other food" item deducts it from the kitchen. **Undo** removes the log and
  restores the quantity exactly.
- **Remaining-meal adjustment.** If the log pushes the day out of range, a proposal resizes the remaining meals.
  It never goes below the calorie or protein minimum and never changes meals already logged. If the minimum
  can't be kept, the menu stays as it is and the reason is shown. Saying not to change meals skips the proposal.
- **API.** `POST /api/extra-logs/preview` (no writes), `POST /api/extra-logs`, and `DELETE /api/extra-logs/{key}`
  (undo). Logged items count in every day total and projection.

| Follow-up release | Changes to verify |
|---|---|
| Existing local fixes awaiting deployment | Auto targets for large profiles no longer return 422. A day outside its targets leaves future meal swaps available. The planner avoids disliked foods when alternatives exist and flags any exception. Off-plan chat reads quantities spoken in words and asks at most twice. |
| New local fixes | Estimate allergen aliases use the nine supported labels. Truncated or empty estimates get one retry. Invalid chat intents ask for clarification. Chinese dish names can match the catalog. Named swaps explain rejected constraints. Point estimates display ranges. Static assets revalidate. Rest targets respect the BMR floor and new manual targets cap at 5,000 kcal. Profile dialogs close on version conflicts. Bag amounts and follow-up wording are handled. |
| Local catalog expansion | Eight new plant-based plates use weighed ingredients and archived USDA nutrient data. The deterministic dietary coverage check generated all 15 planned weeks with zero diet violations. |
| Avo meal selection | Explicit lunch or dinner wording sets the initial meal. The catalog offer lets the user change that selection. If the requested dish conflicts with another meal, the review shows the requested dish and the conflicting meal, with a button to change that meal when it is editable. |

The owner approved application commit `78d5bda` after local review. Its Chrome regression used a
temporary demo database and saved tomato egg rice to lunch after changing the conflicting dinner.
The earlier §13.2 run on `3e37689` returned calorie ranges in 5 of 6 scheduled cases, with zero invalid
estimates and one provider timeout. The §12.8 run on `3fb72f3` passed all 6 cases.

For this rollout, record the full SHA pushed to `feature/v1` using
`git ls-remote origin refs/heads/feature/v1`. Compare it with the **Live** event in Render.

---

## Steps

1. **Open the service.** Render dashboard → `pantry-pilot-demo`.
2. **Check the branch.** Settings → **Build & Deploy** should show `feature/v1`, matching `render.yaml`.
3. **Check environment variables.** This release requires no new variables. If either of these is
   missing, the owner sets it on the Environment page:
   - `DEMO_DB` = `/app/state/demo.db`
   - `FDC_API_KEY` = the owner's USDA key

   Check that these already exist, and leave them unchanged: `ZHIPU_API_KEY`, `DEMO_PASSCODE`, `APP_ENV=cloud`,
   `MODEL_PROVIDER=glm`, `SEED_DEMO=1`, `APP_TIMEZONE`, `PORT=8000`, `STATE_DB=/app/state/planner.db`.
   Optional: `GLM_TEXT_MODEL` may be `glm-4.7-flash` (default) or `glm-4.7-flashx`; any other value stops the app.
4. **Deploy.** An approved push to `feature/v1` starts an automatic deploy. Check **Events** for the
   new commit. If no deploy starts, the owner can check **Auto-Deploy** in Settings or use
   **Manual Deploy → Deploy latest commit**. [Render deploy documentation](https://render.com/docs/deploys)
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
Expect `"ready": true`. This checks that the app has a model key configured. The chat checks below
verify that the provider accepts requests.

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
- [ ] On a demo day with **Tomato egg rice with chicken** at dinner, use the catalog offer for lunch.
  The lunch review should show **Tomato egg with ready-cooked rice**, explain the dinner conflict, and offer
  **Change dinner**. Opening that review leaves both meals as planned until you confirm a change.
- [ ] Ask Avo replies. "Avo is busy" means GLM is rate-limited (HTTP 429); wait and retry. This is not a deploy problem.
- [ ] In demo mode, Me → ⚙️ → **Reset demo data** puts the sample week back.

---

## Roll back

In Render **Deploys**, the owner can select the previous successful deploy and choose **Rollback**.
Verify that the previous commit shows as **Live** before running the health check again. A dashboard
rollback disables auto-deploy. After the issue is fixed, the owner can reenable it in Settings.
[Render rollback documentation](https://render.com/docs/rollbacks)

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Deploy fails at start with a passcode message | `DEMO_PASSCODE` is missing or under 16 characters |
| `/api/mode` lists only `personal` | `DEMO_DB` is not set |
| No USDA results; nutrition shows "estimate" | `FDC_API_KEY` is not set or invalid |
| Chat, scan or "Plan this week" fail with 503 | `ZHIPU_API_KEY` is not set or invalid |
| Chat says "Avo is busy" | BigModel rate limit (429); not a deploy problem |
| Old screens still show | Check the Live commit and the static asset response. Updated builds serve `Cache-Control: no-cache` on `/static/*`. |

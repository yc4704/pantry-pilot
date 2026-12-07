# Share the PantryPilot demo on Render

This deploys the existing FastAPI backend and both frontends together. GLM still runs at BigModel. Teammates need only the hosted `/mobile` URL and the team passcode; they do not need a model key, Python, Docker or a local model.

## Current hosted service

For model throttling, cooldowns and error-reference lookup, see [Model errors and retries](model-reliability.md).

- Team demo: **https://pantry-pilot-demo.onrender.com/mobile** (desktop: `/`).
- Render service: `pantry-pilot-demo`, Docker Free, Ohio; deployed branch: **`feature/mobile-cloud-integration`**.
- Initial live deployment verified December 4, 2026 at commit `b05cb8c`. See the [hosted acceptance record](cloud-integration-verification.md#hosted-acceptance-checks--2026-12-04).
- Share the URL and team passcode privately with teammates. Keep `ZHIPU_API_KEY` in Render environment settings; visitors do not need their own key. Never publish either secret in GitHub or screenshots.
- This service was created as a Web Service using the public repository URL. A GitHub push is not proof of a successful deployment. Check the Render **Live** commit after updates; if automatic deploys are not configured, use **Manual Deploy** for this branch. Re-deployment can reset the shared demo state.

## Recreate the service

1. Sign in to Render using the GitHub account that can authorize `yc4704/pantry-pilot`.
2. Create a **Blueprint**, select this repository and **`feature/mobile-cloud-integration`**, and use `render.yaml`. Review that the service plan is **Free**. The reviewed version is also synchronized to `main`; keep the selected deployment branch consistent with the blueprint.
3. Supply **ZHIPU_API_KEY** in Render's secret/environment prompt: the complete BigModel standard API key. The blueprint generates a random **DEMO_PASSCODE**. Retrieve that passcode from the service's Environment panel and share it privately with teammates. Do not put either value in GitHub, frontend code, URLs or screenshots.
4. The blueprint sets `APP_ENV=cloud`, `MODEL_PROVIDER=glm`, `SEED_DEMO=1`, `APP_TIMEZONE=America/New_York`, `PORT=8000` and `STATE_DB=/app/state/planner.db`. Docker starts one worker using `python scripts/start_server.py`. No separate frontend build or CORS configuration is needed.
5. Wait for a successful build and `/health` check. Open the HTTPS service URL plus `/mobile`, enter the team passcode, and test the checklist below.

Alternatively create **New → Web Service → Docker** on the same branch, choose Free, and supply the environment variables above manually. Choose a random passcode of at least 16 characters. Leave the Docker command at its default; `/health` is the health check path. Configure automatic deploys for this branch if desired. If merging into another branch later, update the blueprint's branch setting too.

## What access protection does

- All application data and API endpoints, including photo uploads, require the passcode or an authenticated session. `/health`, the login page and its script are public.
- Login sets an eight-hour signed HttpOnly, SameSite=Strict cookie; cloud cookies require HTTPS. Wrong credentials are rejected; ten login attempts per minute are allowed for the shared service. Rotating the passcode invalidates existing sessions.
- Cloud mode (or Render's `RENDER=true`) refuses to start without a passcode of at least 16 characters. Local development stays unchanged with an empty passcode and `APP_ENV=local`.
- One model request can execute at a time; at most twelve model requests per minute are admitted to the shared demo gate. Busy/limited requests return 429 with Retry-After. These bounds are process-local: keep **one worker and one instance**. They do not expand BigModel's own quota.
- Same-origin browser writes are checked. Programmatic clients may use `Authorization: Bearer <team passcode>`; this is the team credential, **not** the BigModel key.
- Sign out is available in Me. This is a shared workspace, not individual accounts or isolated user data.

## Data and model boundaries

The bundled recipe catalog remains in the image. User settings, meal plans, logs and pantry edits are SQLite state. On Render Free, local changes disappear on sleep, restart or redeploy. The service sleeps after 15 minutes without traffic and may take about a minute to wake. Initialization creates a checked sample week only for an empty workspace: it skips saved profiles, any approved plan (including an older week), and this week's draft. It never restores lost personal data. The sample uses a deterministic starter plus real validation, not a live GLM response. Real chat, generation and photo recognition still require the server's GLM key.

For durable portfolio use, add persistent storage and user isolation before advertising personal tracking. A free Render Postgres database also has a 30-day expiry, so merely switching to that does not create permanent free storage.

## Acceptance checklist after deployment

- Without logging in: `/mobile` goes to login and `/api/profile` returns 401; `/health` returns 200.
- After login: Today, Week, Kitchen, Me and Ask Avo load. The English recipe titles and cooking steps are visible, including Pasta with meat sauce.
- Generate a real weekly plan, review and approve it; ask Avo to replace dinner, verify the proposal, then confirm. Model failures must show a real error rather than a fabricated success.
- Upload a nonprivate food test photo; inspect suggestions, fill amounts and confirm before saving. Check manual pantry entry still works without the model.
- Log a meal and undo it; verify inventory changes and restores. Check the remaining-week grocery list updates.
- Test a second browser session, including simultaneous model requests and sign-out. Remember both sessions share the same data.
- Re-deploy or restart once to observe the disclosed reset behavior. Warm the service before a classroom demo; keep a local/video backup.

## Official references checked 2026-12-04

- [Render Free limits](https://render.com/docs/free)
- [Docker deployment](https://render.com/docs/docker)
- [Blueprint fields](https://render.com/docs/blueprint-spec)

The current service has passed a real Render-to-BigModel text replacement check. Hosted photo recognition and the remaining acceptance checks are still pending; consult the linked acceptance record rather than treating deployment success as full feature verification.

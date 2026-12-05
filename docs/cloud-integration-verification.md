# Mobile integration and deployable team demo — 2026-12-04

The implementation is on `feature/mobile-cloud-integration`, based on the contributed mobile frontend. The [hosted mobile demo](https://pantry-pilot-demo.onrender.com/mobile) runs on Render. Initial deployment and the hosted checks below used commit `b05cb8c7da4aa58adf117b684965fc091afbc825`. The later English submission cleanup synchronizes the reviewed version to `main`; the branch inventory below is the earlier integration snapshot.

## Which branches were inspected

All tracked blobs in each remote branch snapshot were read, with exact revisions and file inventories recorded in [branch-audit-20261204.json](../artifacts/branch-audit-20261204.json). Shared blobs are identical Git objects, not independent implementations.

| Branch | Revision | Files | Integration decision |
|---|---|---:|---|
| `main` | `dcd89de` | 780 | Already contained in mobile frontend; retain data and tools |
| `feature/mobile-today-backend` | `d672e6f` | 820 | Already contained; retain training, search and fitness meal changes |
| `feature/mobile-frontend` | `c621d7d` | 848 | Base for this integration; includes latest 14 design reference exports |
| `docs/v0-mobile-handoff` | `63678bc` | 782 | One unique documentation commit; reviewed as historical draft, not merged over current API contracts |

The older handoff's two documents remain available in [that branch](https://github.com/yc4704/pantry-pilot/tree/docs/v0-mobile-handoff/docs/handoff). Current contracts are [backend workflows](backend-workflows-api.md), [Today](mobile-today-api.md), [training check-ins](training-checkin-api.md) and the [mobile endpoint map](mobile-frontend.md). The final fetch found no additional teammate commits.

## Mobile implementation and integration changes

The contributed plain HTML/CSS/JS mobile app includes Today, Week, Kitchen, Me, Ask Avo, camera/manual inventory entry, meal detail views and confirmation sheets. Backend additions include pantry deduction on logging with undo, three verified replacement options, and remaining-week groceries based on unlogged meals. Those changes, styles and reference designs are retained.

This integration adds:

- Nine reviewed English title/instruction translations and English ingredient display. Original source text and all quantities, IDs, nutrition and price fields are preserved. Source-text fingerprints prevent silently reusing translations after the source changes. Existing saved Chinese titles resolve in the mobile UI.
- Desktop review cards accept both source and composed-meal record schemas, fixing the undefined `.map` error.
- A server-side team passcode gate for all app/data/model endpoints, signed eight-hour cookies, HTTPS cookies in cloud mode, same-origin write checks, login throttling and one simultaneous model request. Provider keys remain server-side. Local development without a passcode remains unchanged.
- A single-worker Docker startup, optional initialization of an empty demo workspace, a Render Free blueprint and a [deployment guide](render-deployment.md). Existing profiles, approved plans and current-week drafts are preserved by automatic startup.

The production catalog remains **56 records / 41 standalone choices / 167 ingredients**. This is a display/deployment change, not an expansion or a nutrition-target change.

## Verification

- **213 Python tests passed**, with one existing upstream Starlette/AnyIO deprecation warning; **15 Node tests passed**. New regressions cover display invariants, stale translations, desktop review schema compatibility, auth, malformed/expired cookies, concurrency and non-overwriting startup. The existing-profile seed problem and malformed-cookie error were reproduced before fixing them.
- Docker image built and started with a temporary internal database, seed enabled and no GLM key. The example week passed the real tools using the explicitly named deterministic starter. No user's live plans or inventory were modified.
- Headless Chromium exercised seven mobile routes at 390px width with no horizontal overflow, actual meal logging/undo, desktop menu/library rendering and login/logout. Nine translated detail views and old titles were additionally checked through **render-only response fixtures**; these fixtures do not constitute valid approved meal plans. No browser script errors were observed. [Browser results](../artifacts/cloud-browser-verification.json).
- Real GLM tests used an isolated database and a synthetic profile, not a deployed Render service. The first run returned rate limits for text and image. On one later serial retry, weekly generation returned **21 meals, passed checks, 21.44s**; chat replacement passed in **5.14s**, left the saved plan unchanged until approval, and approval succeeded. [First attempt](../artifacts/cloud-glm-first-attempt.json), [retry results](../artifacts/cloud-glm-verification.json).
- **Photo recognition remained HTTP 429 (provider rate limit) in both runs.** The overall live smoke is therefore marked `passed: false`. This is not evidence that a kitchen-photo accuracy target has been met. The app keeps manual inventory entry available; no paid/model fallback was introduced.

## Hosted acceptance checks — 2026-12-04

These are observations from the actual Render service, separate from the earlier local tests:

- Render reported **Live**, Docker **Free**, branch `feature/mobile-cloud-integration`, deployed commit `b05cb8c`. The public `/health` response was `{"status":"ok","recipes":56,"version":"0.1.0"}`.
- Opening `/mobile` without a session redirected to `/login`. The configured team passcode successfully opened the mobile app; no credentials were added to repository files.
- Today showed the December 4 training-day sample: **2,399 kcal / 155 g protein**, against **2,300–2,900 kcal / at least 110 g protein**. Week showed **7 of 7 days on target**. This is the initialized sample plan, not evidence of fresh weekly GLM generation on Render.
- Kitchen loaded pantry entries and remaining purchase quantities in English. These observations are not a full audit of every translated recipe or route.
- A real Ask Avo request, “Replace today's dinner with another verified recipe,” returned a checked alternative: **Stuffed potato with chicken and almonds**, replacing **Turkey rice stir-fry with chicken and almonds**. The proposed daily totals were **2,368 kcal / 149 g protein**, with **Checks passed** and an explicit **Confirm & save** action. The proposal was not approved during this check.
- The photo-upload flow opened, but computer-use tooling stopped at the file picker because it could not verify the active browser URL. **No hosted recognition result was obtained**; this is a test interruption, not a confirmed application or provider failure. Earlier local provider HTTP 429 results remain recorded above.

## Remaining acceptance work

Complete the [deployment checklist](render-deployment.md#acceptance-checklist-after-deployment) on the actual HTTPS service: fresh weekly GLM generation and approval, photo recognition and amount confirmation, log/undo, concurrent sessions, logout, and restart/reset behavior. Previous local checks do not substitute for these hosted checks. Free hosting resets ephemeral SQLite state; demo initialization does not restore lost records. All teammates share one workspace. Durable storage and individual accounts remain outside this course-demo scope.

Existing planning limits remain: some high-target/allergen combinations and changes after a small logged breakfast can fail. The bounded planner reports unmet constraints rather than lowering targets.

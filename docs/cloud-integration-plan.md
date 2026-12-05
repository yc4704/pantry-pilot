# Integration design: English display and shared deployment

Design and implementation decisions, December 4, 2026. The integration combines the existing mobile/desktop interfaces and backend with an English presentation layer and guarded Render deployment. Verification is recorded [separately](cloud-integration-verification.md).

## Source and branch preservation

The integration starts from the latest mobile frontend, which already contains the relevant backend changes. `artifacts/branch-audit-20261204.json` records the inspected branch commits and containment. Original source data, design exports and regression evidence are retained.

## English presentation

`data/english_display.json` contains reviewed translations applied to copies in `app/presentation.py`. IDs, quantities, nutrition and original source records are unchanged. Source fingerprints detect stale translations. Mobile title lookup also resolves older saved titles without rewriting historical nutrition snapshots. The desktop source-review renderer handles missing arrays.

## Shared access

`app/access.py` uses a server-side passcode gate and signed HttpOnly cookies. Login and health are public; app pages, APIs, photo uploads and mutations require access. Tests cover expiration, logout, cross-origin writes, missing cloud configuration, request limits and model concurrency. Provider keys never reach the browser. The app runs as one worker with one shared workspace.

## Initialization and hosting

`SEED_DEMO=1` initializes a sample plan only when the workspace is empty, using deterministic seed logic and the real verifier. Existing profiles, drafts and historical plans are preserved. This avoids overwriting data on restart but cannot restore state lost from ephemeral storage. A new week remains a user action.

Render configuration is in `render.yaml`, with deployment steps in [render-deployment.md](render-deployment.md). A successful local build is distinct from a successful hosted deployment. The verification record distinguishes local tests, genuine model requests and hosted observations.

# Project guide

The reviewed app is on `main` and `feature/mobile-cloud-integration`; Render tracks the integration branch. Start with the [README](../README.md), [quickstart](../QUICKSTART.md) and [verification record](../VERIFICATION.md). The hosted demo requires a privately shared passcode; local developers configure their own `.env`.

## Components

| Area | Main files | Responsibility |
|---|---|---|
| Planning | `app/agent.py`, `app/practical.py`, `app/portions.py` | Bounded generation, verification and repair |
| Arithmetic and quality | `app/core.py`, `app/quality.py` | Nutrients, quantities, prices and meal policies |
| Application state | `app/store.py`, `app/daily.py` | Approved plans, settings, logs and transactions |
| Interface | `static/`, `static/mobile/` | Desktop and mobile workflows |
| Data | `data/`, `data_import/` | Reviewed records, sources and reproducible builders |
| Evaluation | `tests/`, `evaluation/`, `artifacts/` | Regression tests, independent calculations and dated evidence |

## Reporting the implementation

The project uses pretrained GLM APIs, filtered catalog retrieval and an explicit Python agent workflow. It does not implement the earlier proposal's LangGraph, FAISS or CNN fine-tuning. Food.com was audited but is not the production calculation source. USDA nutrition extracts support selected estimates; ERS/BLS retail prices are not integrated.

The production catalog has 56 records and 41 standalone planning options. The 612-source archive is a separate discovery/review layer. Review events, recipe variants and complete-meal combinations should not be described as distinct newly collected source recipes.

Report test-double, deterministic and live-model results separately. The original six-profile experiment informed development and is not held out. The [verification record](../VERIFICATION.md) preserves both successful checks and provider failures.

## Collaboration

Use focused branches and pull requests. Rebuild a local container after pulling changes; pulling Git alone does not update a running server. Provider keys and the demo passcode are configured outside Git. The hosted service shares plans, pantry and logs, so coordinate demonstrations and avoid using it for independent evaluation runs.

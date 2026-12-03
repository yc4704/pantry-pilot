# Data foundation audit

Read `../../docs/数据与功能优先项审计.md` first. This is a research/design deliverable, not the new production catalog or planner.

## Reproduce offline

From the meal-planner root:

```powershell
.\.venv\Scripts\python.exe -m research.data_foundation.audit_current
.\.venv\Scripts\python.exe -m pytest tests/test_data_audit.py -q
```

`coverage_report.json` contains original profile settings, filtered candidates, optimistic nutrient bounds, restricted-search witnesses and two arithmetic checks. `coverage_summary.csv` is its compact human-readable export. Original application data and original model study remain unchanged.

The search enumerates quarter-serving choices for the current one-recipe-per-slot model, repeating one day seven times. It is intentionally NOT the proposed production solver; variety, meal composition, realistic meal portions and observed prices are absent. A witness proves only current numerical constraints. No result proves optimality across arbitrary weeks. A miss is not a global infeasibility proof.

`source_registry.json` records source-read scope and unknowns. No new raw corpus was downloaded: network access failed inside the sandbox, and the escalation request was declined. No alternative download route was attempted. Web document inspection and pre-existing local data underpin the conclusions.

`meal_contract_example.json` is a placeholder design example with null unknowns, not a real recipe or executable JSON schema. `acceptance_cases.json` contains 23 developmental test definitions; only three have this phase's audit evidence, not end-to-end product acceptance. The remainder are definition-only, including new features not implemented yet.

This work does not change the current web app, consume pantry stock, retrain a model, or publish a repository.

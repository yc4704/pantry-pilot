# Historical data-foundation audit

Start with [the initial audit](../../docs/data-readiness-audit.md). These files describe the early catalog and proposed contracts; they are not the current production catalog or planner.

```sh
python -m research.data_foundation.audit_current
python -m pytest tests/test_data_audit.py -q
```

`coverage_report.json` retains profile settings, filtered candidates, optimistic nutrient bounds, restricted-search witnesses and independent arithmetic checks. `coverage_summary.csv` is the compact export. Re-running scripts against changed application data may differ from the saved historical record.

The original search enumerated quarter-serving choices for a one-recipe-per-slot model and repeated one day seven times. It did not include the later variety, complete-meal, realistic-portion or observed-price requirements. A witness proves only the tested numerical constraints; a miss is not global infeasibility.

`source_registry.json` records the sources inspected and remaining unknowns at that stage. The larger archive was imported later, as described in [recipe import review](../../docs/recipe-import-review.md).

`meal_contract_example.json` is a design example with null unknowns, not a real recipe or executable schema. `acceptance_cases.json` contains 23 development definitions. Only three had audit evidence at that stage, rather than end-to-end acceptance. Chinese source examples and language fixtures are retained as data. Current outcomes are in [VERIFICATION.md](../../VERIFICATION.md).

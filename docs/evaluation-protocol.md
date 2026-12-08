# Development acceptance and evaluation protocol

## Current entry point

The [multi-turn and photo follow-up](workflow-and-photo-evaluation-20261208.md) records six real text requests, two rate-limited vision requests, persistence checks and the remaining human-evaluation work. The [review packet](../evaluation/review_pack/README.md) contains blank forms, not completed ratings.

`python -m evaluation.run` regenerates the saved December 8 report and CSV without calling a model. See [the pilot report](evaluation-current-pilot-20261208.md) for 48 recorded trials and their limitations.

For an intentional new study, run `python -m evaluation.run --live --output artifacts/my-new-study.json`. This uses real Flash and FlashX calls and may incur charges. Use an incomplete output file to resume; completed studies are preserved. Compare search-only planning, model selection, and final qualified output separately. The current pilot has 12 search scenarios and 36 application-level model calls, plus any adapter retries.

The old model-first replay reused a whole-week model draft. The current planner expects a choice index among verified plans, so that replay is incompatible and its CLI is retired. Historical results are retained as historical evidence, not current system performance. Regression tests are separate from these effectiveness measurements.

The initial machine-readable specification is `research/data_foundation/acceptance_cases.json`: 23 development definitions covering feasibility, meal quality, missing data, inventory, prices, revisions, errors and language understanding. These definitions are not 23 completed tests and are not a held-out benchmark.

## Separate outcome types

1. **Arithmetic and state correctness:** quantities, units, pantry deduction and rejection of invalid writes. Regression success is evidence for tested behavior, not a guarantee of no future defects.
2. **Task completion:** planning or revision success on cases with verified data and reference solutions. Report infeasible cases separately from feasible-task completion.
3. **Practical usability:** complete meals, realistic portions, repetition, cooking time, purchasing and user willingness to follow the plan. Passing arithmetic does not establish usability.

The initial audit supplied numerical evidence for NUM-01, NUM-02 and COV-01 only. Other cases were definition-only at that stage. Do not retroactively mark them passed from unrelated tests; current implementation evidence is in [VERIFICATION.md](../VERIFICATION.md).

## Experimental record

Record the catalog hash, price snapshot, model/backend configuration, prompt/tool versions, actual input/output, failure category and latency for every run. The six original profiles informed development and cannot be relabeled as held out. Freeze a separate evaluation set before further tuning, and update reference feasibility when data changes.

For supported AI tasks, repeat runs at least three times and report variation. Measure field extraction, modification scope, preservation of locked meals, constraint satisfaction, preference satisfaction, errors and P50/P95 latency. The initial 90% completion aspiration was an unfrozen design target, not an achieved result.

Compare structured forms plus tools, model interpretation plus the same tools, and the complete revision workflow to isolate the model's contribution. Identify test doubles and provider errors explicitly. User willingness, actual cooking time and purchase differences require user studies; no satisfaction result should be inferred from unit tests.

## Known specification gaps

Early daily-total checks admitted tiny breakfasts and oversized dinners; later meal policies address this failure mode. The initial AI-01 definition asks for a dinner-only time limit and a distinction between active and waiting time. Those requirements exceed the current global total-time field and must not be counted as supported without additional implementation.

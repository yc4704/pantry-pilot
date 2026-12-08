# Development evaluation: search-first planning and GLM

This is a small development pilot, not a comprehensive or held-out evaluation.

Application commit: `f982fa6dd83e34316d8382aef8c606601a59434b`.
Catalog SHA-256: `657571738b0c6ef33baea25484175da658cbec406ba4637d28008b8d3dd2e210`.
Started (UTC): 2026-12-08T05:57:11.816515+00:00. Finished (UTC): 2026-12-08T06:18:47.772820+00:00.

## Method

- Ran the local application with real BigModel API calls and isolated temporary databases. These times are not Render latency.
- Twelve search-only scenarios; standard and fitness planning plus four chat intents repeated three times per model. Model order alternated between repeats.
- Search-only intentionally bypasses the model. Its verified_fallback label is an ablation, not an actual provider failure.
- The two real models are glm-4.7-flash and glm-4.7-flashx. Targets were not lowered. Vision configuration was not changed.
- Planning is independently checked against catalog arithmetic and practical portion/repetition rules. Shared source data means this does not independently validate nutrition labels.
- Chat pass means the expected action and no approved-state mutation. It does not by itself establish replacement feasibility, answer quality, or successful confirmation.
- Up to 36 application-level model calls; existing chat retries can produce additional HTTP attempts. Token usage and monetary cost were not captured.
- Each call creates a fresh model client. This does not test shared-client cooldown behavior or concurrent usage.
- A date-type error in the evaluation harness interrupted the first run before chat. It was fixed and the run resumed from saved results without repeating completed requests.

## Search-only scenario coverage

| Scenario | Qualified plan | Independent constraints | Practical rules | Seconds |
|---|---|---|---|---:|
| standard | True | True | True | 8.783 |
| budget | True | True | True | 30.196 |
| quick | True | True | True | 3.857 |
| no_peanut | True | True | True | 8.368 |
| zero_budget | False | False | False | 0.494 |
| uncovered_cuisine | True | True | True | 16.033 |
| fitness | True | True | True | 1.149 |
| quick_fitness | True | True | True | 0.493 |
| no_milk | False | False | False | 0.069 |
| no_egg | True | True | True | 1.289 |
| ten_minutes | False | False | False | 0.001 |
| high_target | False | False | False | 0.002 |

Search failure means the bounded search did not find a qualified plan; it is not proof that no feasible plan exists. Zero budget and extreme targets are boundary probes, not ordinary supported tasks. The legacy scenario name uncovered_cuisine now requests Chinese preference; numerical success does not establish cuisine satisfaction.

## Real model results

| Task | Model | Passed / total | Model-selected plans | Median seconds (all attempts) | Range seconds | Errors |
|---|---|---:|---:|---:|---:|---|
| planning | glm-4.7-flash | 6/6 | 0 | 5.044 | 1.528–34.123 | {'model_provider_rejected': 5, 'model_timeout': 1} |
| planning | glm-4.7-flashx | 6/6 | 5 | 13.129 | 2.318–41.599 | {'model_timeout': 1} |
| chat | glm-4.7-flash | 3/12 | 0 | 17.731 | 17.117–107.267 | {'model_rate_limited': 8, 'model_timeout': 1} |
| chat | glm-4.7-flashx | 11/12 | 0 | 36.486 | 6.733–90.394 | {'model_timeout': 1} |

Latency includes failures: the free model often fails quickly, so its lower all-attempt median is not evidence of faster useful answers. These are provider-and-system observations in one test window, not a controlled comparison of intrinsic reasoning ability.

The planning adapter labels the immediate free-model rejections as model_provider_rejected. During execution, console logs identified these as HTTP 429 / provider code 1305. The structured trace loses this distinction; preserving upstream status/code in planning evaluation logs is a follow-up.

Successful chat requests were checked for action selection and unchanged approved state. Failed calls were not separately audited for persisted state. No claim of comprehensive mutation-safety coverage is made.

## Diagnosed coverage gap

The milk-free scenario has 1 eligible breakfast recipe(s) after retrieval and portion filtering: ['cn-howtocook-tomato-egg-rice']. The breakfast repeat limit is 4 per recipe per week. One recipe limited to four appearances cannot fill seven breakfasts; this particular failure has a concrete catalog/policy bottleneck.

A qualified fallback plan is a system success but not a successful model selection. This distinction must remain visible in the final report. With only six planning and twelve chat trials per model, these results cannot establish general superiority. No P95 claim is made from this small sample.

## What remains before a complete effectiveness evaluation

1. Use a held-out set of user profiles, paraphrases, and multi-turn edits. Review proposed replacements and actually confirm/reject them in isolated state.
2. Evaluate real ingredient photos with human labels across lighting, clutter, packaging, and non-food images. Report precision, recall, failures, latency, and inventory confirmation separately. The previous single-photo live check is only smoke evidence.
3. Add human judgments of meal practicality and preference satisfaction. Current planner options largely reorder a fixed recipe set; model selection alone does not prove better food variety.
4. Investigate milk-free coverage and other unsupported constraints without relaxing the original targets. Distinguish catalog gaps from search limits using targeted feasibility checks.
5. Measure deployed end-to-end latency and a small concurrent-use scenario separately. This run does not test browser uploads, Render networking, or deployment persistence.

6. Add a total user-facing time budget for chat: sequential retries and a per-attempt timeout can exceed 90 seconds overall. Keep quick actions available while reporting provider failures honestly.

## Course requirement interpretation

The supplied assignment screenshots require an appropriate GenAI application, runnable Docker/FastAPI code, a report, and a presentation. They do not explicitly require comparing multiple models. The search-only ablation and Flash/FlashX pilot support the report, but neither replaces real task-effectiveness evaluation.

## Reproduction and evidence

- Run `.venv/Scripts/python.exe -m evaluation.current_pilot` from the repository root with the existing server-side key. It resumes the dated JSON; archive that file before an intentional fresh run.
- Run `.venv/Scripts/python.exe -m evaluation.summarize_current_pilot` to regenerate this report and CSV without API calls.
- Raw results: `artifacts/current-pilot-20261208.json`; case table: `artifacts/current-pilot-20261208.csv`.
- This runner evaluates the current search-first workflow. The former model-first replay protocol was not used; evaluation.run now routes to the current workflow and evaluation.replay is retired.

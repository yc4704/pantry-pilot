"""Summarize saved real-call results without making additional API calls."""
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median

from app.core import load_catalog, retrieve
from app.quality import portion_options
from app.schemas import Profile
from evaluation.independent import practical_score


def main():
    source = Path('artifacts/current-pilot-20261208.json')
    data = json.loads(source.read_text(encoding='utf-8'))
    catalog = load_catalog()
    profiles = {c['id']: Profile(**c['profile']).model_dump() for c in data['cases']}
    rows = []
    for run in data['runs']:
        row = {k: run.get(k, '') for k in ('task', 'case', 'model', 'repeat', 'passed', 'execution', 'seconds', 'action', 'error_code', 'state_unchanged')}
        if run['task'] == 'planning':
            row['error_code'] = ','.join(t['error_code'] for t in run['result']['trace'] if 'error_code' in t)
            practical = practical_score(profiles[run['case']], run['result']['meals'], catalog)
            row['independent_constraints_met'] = run['metrics']['all_constraints_met']
            row['practical_checks_met'] = practical['practical_checks_met']
            row['failure_codes'] = ','.join(sorted({v['code'] for v in run['result']['assessment']['violations']}))
        elif run.get('result', {}).get('proposal'):
            row['replacement_found'] = run['result']['proposal'].get('replacement_found', False)
        rows.append(row)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with Path('artifacts/current-pilot-20261208.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    lines = ['# Development evaluation: search-first planning and GLM', '',
             'This is a small development pilot, not a comprehensive or held-out evaluation.', '',
             f"Application commit: `{data['code_commit']}`.",
             f"Catalog SHA-256: `{data['catalog_sha256']}`.",
             f"Started (UTC): {data['started_utc']}. Finished (UTC): {data.get('finished_utc', 'INCOMPLETE')}.", '',
             '## Method', '',
             '- Ran the local application with real BigModel API calls and isolated temporary databases. These times are not Render latency.',
             '- Twelve search-only scenarios; standard and fitness planning plus four chat intents repeated three times per model. Model order alternated between repeats.',
             '- Search-only intentionally bypasses the model. Its verified_fallback label is an ablation, not an actual provider failure.',
             '- The two real models are glm-4.7-flash and glm-4.7-flashx. Targets were not lowered. Vision configuration was not changed.',
             '- Planning is independently checked against catalog arithmetic and practical portion/repetition rules. Shared source data means this does not independently validate nutrition labels.',
             '- Chat pass means the expected action and no approved-state mutation. It does not by itself establish replacement feasibility, answer quality, or successful confirmation.',
             '- Up to 36 application-level model calls; existing chat retries can produce additional HTTP attempts. Token usage and monetary cost were not captured.',
             '- Each call creates a fresh model client. This does not test shared-client cooldown behavior or concurrent usage.',
             '- A date-type error in the evaluation harness interrupted the first run before chat. It was fixed and the run resumed from saved results without repeating completed requests.', '',
             '## Search-only scenario coverage', '',
             '| Scenario | Qualified plan | Independent constraints | Practical rules | Seconds |',
             '|---|---|---|---|---:|']
    for r in rows:
        if r['model'] == 'search_only':
            lines.append(f"| {r['case']} | {r['passed']} | {r['independent_constraints_met']} | {r['practical_checks_met']} | {r['seconds']:.3f} |")
    lines += ['', 'Search failure means the bounded search did not find a qualified plan; it is not proof that no feasible plan exists. Zero budget and extreme targets are boundary probes, not ordinary supported tasks. The legacy scenario name uncovered_cuisine now requests Chinese preference; numerical success does not establish cuisine satisfaction.', '',
              '## Real model results', '',
              '| Task | Model | Passed / total | Model-selected plans | Median seconds (all attempts) | Range seconds | Errors |',
              '|---|---|---:|---:|---:|---:|---|']
    for task in ('planning', 'chat'):
        for model in ('glm-4.7-flash', 'glm-4.7-flashx'):
            group = [r for r in rows if r['task'] == task and r['model'] == model]
            if not group:
                continue
            times = [r['seconds'] for r in group]
            errors = dict(Counter(r['error_code'] for r in group if r['error_code']))
            lines.append(f"| {task} | {model} | {sum(r['passed'] for r in group)}/{len(group)} | {sum(r['execution']=='model_selected' for r in group)} | {median(times):.3f} | {min(times):.3f}–{max(times):.3f} | {errors} |")
    lines += ['', 'Latency includes failures: the free model often fails quickly, so its lower all-attempt median is not evidence of faster useful answers. These are provider-and-system observations in one test window, not a controlled comparison of intrinsic reasoning ability.', '',
              'The planning adapter labels the immediate free-model rejections as model_provider_rejected. During execution, console logs identified these as HTTP 429 / provider code 1305. The structured trace loses this distinction; preserving upstream status/code in planning evaluation logs is a follow-up.', '',
              'Successful chat requests were checked for action selection and unchanged approved state. Failed calls were not separately audited for persisted state. No claim of comprehensive mutation-safety coverage is made.']
    milk_free = [r['id'] for r in retrieve(Profile(**profiles['no_milk']), catalog)
                 if 'breakfast' in r['meal_types'] and portion_options(r, catalog)]
    lines += ['', '## Diagnosed coverage gap', '',
              f"The milk-free scenario has {len(milk_free)} eligible breakfast recipe(s) after retrieval and portion filtering: {milk_free}. The breakfast repeat limit is {catalog['meal_quality_policy']['breakfast_repeat_limit']} per recipe per week. One recipe limited to four appearances cannot fill seven breakfasts; this particular failure has a concrete catalog/policy bottleneck."]
    lines += ['', 'A qualified fallback plan is a system success but not a successful model selection. This distinction must remain visible in the final report. With only six planning and twelve chat trials per model, these results cannot establish general superiority. No P95 claim is made from this small sample.', '',
              '## What remains before a complete effectiveness evaluation', '',
              '1. Use a held-out set of user profiles, paraphrases, and multi-turn edits. Review proposed replacements and actually confirm/reject them in isolated state.',
              '2. Evaluate real ingredient photos with human labels across lighting, clutter, packaging, and non-food images. Report precision, recall, failures, latency, and inventory confirmation separately. The previous single-photo live check is only smoke evidence.',
              '3. Add human judgments of meal practicality and preference satisfaction. Current planner options largely reorder a fixed recipe set; model selection alone does not prove better food variety.',
              '4. Investigate milk-free coverage and other unsupported constraints without relaxing the original targets. Distinguish catalog gaps from search limits using targeted feasibility checks.',
              '5. Measure deployed end-to-end latency and a small concurrent-use scenario separately. This run does not test browser uploads, Render networking, or deployment persistence.', '',
              '6. Add a total user-facing time budget for chat: sequential retries and a per-attempt timeout can exceed 90 seconds overall. Keep quick actions available while reporting provider failures honestly.', '',
              '## Course requirement interpretation', '',
              'The supplied assignment screenshots require an appropriate GenAI application, runnable Docker/FastAPI code, a report, and a presentation. They do not explicitly require comparing multiple models. The search-only ablation and Flash/FlashX pilot support the report, but neither replaces real task-effectiveness evaluation.', '',
              '## Reproduction and evidence', '',
              '- Run `.venv/Scripts/python.exe -m evaluation.current_pilot` from the repository root with the existing server-side key. It resumes the dated JSON; archive that file before an intentional fresh run.',
              '- Run `.venv/Scripts/python.exe -m evaluation.summarize_current_pilot` to regenerate this report and CSV without API calls.',
              '- Raw results: `artifacts/current-pilot-20261208.json`; case table: `artifacts/current-pilot-20261208.csv`.',
              '- This runner evaluates the current search-first workflow. The former model-first replay protocol was not used; evaluation.run now routes to the current workflow and evaluation.replay is retired.', '']
    Path('docs/evaluation-current-pilot-20261208.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'runs':len(rows), 'finished':data.get('finished_utc'), 'report':'docs/evaluation-current-pilot-20261208.md'}))


if __name__ == '__main__':
    main()

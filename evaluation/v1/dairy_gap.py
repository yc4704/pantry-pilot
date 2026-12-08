"""§4.1 D0–D4: does the user's own dairy-free breakfast fill the baseline "排除奶类" gap?

Same targets and constraints as the baseline `no_milk` case (artifacts/current-pilot-20261208.json):
budget 90, 1800–2400 kcal, protein ≥ 80 g, milk avoided, no pantry. Each case starts from an empty
temporary database. Model off (search only), USDA off: every dish line comes from the catalog.

Run: python -m evaluation.v1.dairy_gap
"""
import json
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import ROOT, client, dish_from_catalog, finish, fixed_clock, ok, plan_and_approve, save_profile, start

OUT = 'artifacts/v1-dairy-gap-20261208.json'
BASELINE = 'artifacts/current-pilot-20261208.json'

# Only 21 catalog ingredients carry reviewed USDA numbers (app.dishes.reviewed_nutrition). Oats, banana,
# bread, tofu and soy milk are not among them: with USDA off they cannot be summed, so the dishes below use
# reviewed ingredients only and every line has source `catalog`. marinara_g is the only reviewed
# ingredient tagged milk in the catalog, so the D4 dish uses it.
OATS = ('Scallion egg fried rice', [('rice_cooked_g', 250, 'g'), ('egg', 2, 'count'), ('scallion_count', 2, 'count'),
                                    ('vegetable_oil', 2, 'tsp')])
TOAST = ('Tomato and boiled egg rice bowl', [('rice_cooked_g', 200, 'g'), ('egg_hardboiled', 3, 'count'),
                                             ('tomato_raw_g', 150, 'g'), ('sesame_oil', 1, 'tbsp')])
MILK_OATS = ('Egg rice with marinara', [('rice_cooked_g', 200, 'g'), ('egg', 2, 'count'), ('marinara_g', 120, 'g')])

CASES = [
    {'id': 'D0', 'dishes': [], 'expect': 'fail',
     'note': 'control: no user dish; v1 alone should change nothing'},
    {'id': 'D1', 'dishes': [(OATS, True)], 'expect': 'pass',
     'note': '1 dairy-free breakfast, prioritized: catalog breakfast ≤4 + own dish ≤3'},
    {'id': 'D2', 'dishes': [(OATS, True), (TOAST, True)], 'expect': 'pass',
     'note': '2 dairy-free breakfasts, prioritized; every dish within the repeat cap'},
    {'id': 'D3', 'dishes': [(OATS, False)], 'expect': 'pass',
     'note': 'same dish as D1, not prioritized: the fix comes from coverage, not priority'},
    {'id': 'D4a', 'dishes': [(MILK_OATS, True)], 'expect': 'save_blocked',
     'note': 'breakfast with milk, prioritized, saved while milk is avoided: the save must be refused'},
    {'id': 'D4b', 'dishes': [(MILK_OATS, True)], 'expect': 'fail', 'milk_after_save': True,
     'note': 'the same milk dish saved before milk was avoided: it must never be planned; the plan still fails'},
]


def baseline_profile():
    report = json.loads((ROOT / BASELINE).read_text(encoding='utf-8'))
    row = next(r for r in report['runs'] if r['case'] == 'no_milk' and r['model'] == 'search_only')
    profile = dict(row['result']['profile'])
    return profile, {'execution': row['execution'], 'seconds': row['seconds'], 'passed': row['passed']}


def run_case(case, profile):
    with TemporaryDirectory() as folder, fixed_clock():
        c = client(Path(folder) / 'eval.db')
        avoid_now = {**profile, 'allergens': [] if case.get('milk_after_save') else profile['allergens']}
        save_profile(c, avoid_now)
        dishes = []
        for (name, lines), prioritized in case['dishes']:
            status, body, preview = dish_from_catalog(c, name, ['breakfast'], lines, prioritized=prioritized)
            dishes.append({'name': name, 'prioritized': prioritized, 'save_status': status,
                           'saved_id': body.get('id') if status == 200 else None,
                           'refusal': body.get('detail') if status != 200 else None,
                           'line_sources': [l['source'] for l in preview['lines']],
                           'line_allergens': sorted({a for l in preview['lines'] for a in l.get('allergens', [])}),
                           'per_serving': preview['per_serving'], 'preview_blocked': preview['blocked']})
        if case.get('milk_after_save'):
            save_profile(c, profile)
        planned_profile = ok(c.get('/api/profile'))['profile']
        started = time.perf_counter()
        proposal, approved = plan_and_approve(c, planned_profile)
        seconds = round(time.perf_counter() - started, 3)
        catalog = ok(c.get('/api/catalog'))
        recipes = {r['id']: r for r in catalog['recipes']}
        meals = proposal['meals']
        breakfasts = sorted((m for m in meals if m['meal'] == 'breakfast'), key=lambda m: m['day'])
        days = []
        for d in range(1, 8):
            todays = [m for m in meals if m['day'] == d]
            kcal = sum(recipes[m['recipe_id']]['nutrition_per_serving']['kcal'] * m['servings'] for m in todays)
            protein = sum(recipes[m['recipe_id']]['nutrition_per_serving']['protein_g'] * m['servings'] for m in todays)
            target = {'kcal_min': profile['kcal_min'], 'kcal_max': profile['kcal_max'], 'protein_min': profile['protein_min']}
            days.append({'day': d, 'meals': len(todays), 'kcal': round(kcal, 1), 'protein_g': round(protein, 1),
                         'meets': len(todays) == 3 and target['kcal_min'] - 0.5 <= kcal <= target['kcal_max'] + 0.5
                         and protein >= target['protein_min'] - 0.05})
        milk_meals = [m for m in meals if 'milk' in recipes[m['recipe_id']].get('allergens', [])]
        user_ids = {'user:' + d['saved_id'] for d in dishes if d['saved_id']}
        codes = Counter(v['code'] for v in proposal['assessment']['violations'])
        passed = proposal['assessment']['passed'] and approved is not None
        if case['expect'] == 'save_blocked':
            met = all(d['save_status'] != 200 and 'milk' in (d['refusal'] or '') for d in dishes) and not passed
        elif case['expect'] == 'fail':
            met = not passed and not milk_meals and not any(m['recipe_id'] in user_ids for m in meals)
        else:
            # Repeat cap over the whole week (breakfast limit 4, mains 4), not only breakfasts.
            repeat_ok = all(n <= 4 for n in Counter(m['recipe_id'] for m in meals).values())
            met = passed and all(d['meets'] for d in days) and not milk_meals and repeat_ok
        return {
            'case': case['id'], 'all_lines_catalog': all(set(d['line_sources']) == {'catalog'} for d in dishes), 'note': case['note'], 'expected': case['expect'], 'met_expectation': met,
            'plan_passed': passed, 'execution': proposal.get('execution'), 'notice': proposal.get('notice'),
            'seconds': seconds, 'dishes': dishes,
            'breakfasts': [{'day': m['day'], 'recipe_id': m['recipe_id'], 'title': recipes[m['recipe_id']]['title'],
                            'servings': m['servings']} for m in breakfasts],
            'breakfast_counts': dict(Counter(recipes[m['recipe_id']]['title'] for m in breakfasts)),
            'user_dish_meals': sum(m['recipe_id'] in user_ids for m in meals),
            'all_meal_counts': dict(Counter(m['recipe_id'] for m in meals)),
            'days': days, 'all_days_meet_targets': all(d['meets'] for d in days),
            'milk_in_plan': len(milk_meals), 'violation_codes': dict(codes),
            'failure_reason': None if passed else (', '.join(sorted(codes)) or proposal.get('execution'))}


def main():
    profile, baseline = baseline_profile()
    report = start('v1 dairy gap D0–D4', 'deterministic', '§1 rows D0–D4 (handoff §4.1)')
    report.update(baseline_case={'source': BASELINE, 'case': 'no_milk', **baseline,
                                 'profile': {k: profile[k] for k in ('budget', 'kcal_min', 'kcal_max', 'protein_min', 'allergens', 'pantry')}},
                  method='Each case: empty temp DB, profile saved via PUT /api/profile, dishes previewed and saved via '
                         '/api/user-recipes (catalog lines only), plan via POST /api/proposals with the model off '
                         '(verified search fallback), approve only if the assessment passed. Per-day totals are '
                         're-summed from /api/catalog, not taken from the proposal.',
                  cases=[])
    for case in CASES:
        row = run_case(case, profile)
        report['cases'].append(row)
        print(json.dumps({k: row[k] for k in ('case', 'expected', 'met_expectation', 'plan_passed', 'seconds',
                                              'breakfast_counts', 'milk_in_plan', 'failure_reason')}, ensure_ascii=False), flush=True)
    report['summary'] = {'cases': len(report['cases']), 'met_expectation': sum(r['met_expectation'] for r in report['cases'])}
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

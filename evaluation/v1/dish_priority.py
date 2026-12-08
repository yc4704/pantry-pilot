"""§12.3 A prioritized dish across 6 scenarios: planned when it fits, dropped when it would break targets or
budget. Each scenario runs twice (prioritized / not) on a fresh temp DB; search-only planning.
§12.2 (an allergen dish can't be saved and is never planned or listed) is covered by
v1-allergen-sweep and v1-dairy-gap; this script adds no separate run for it.

Run: python -m evaluation.v1.dish_priority
"""
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import TZ, WEEK, client, finish, fixed_clock, ok, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-dish-priority-20261208.json'
STANDARD = {'budget': 90, 'kcal_min': 1800, 'kcal_max': 2400, 'protein_min': 80}
KEEP = ('name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition',
        'kcal_low', 'kcal_high', 'estimate_100g', 'allergens')


def L(i, q, u):
    return {'name': i, 'ingredient_id': i, 'quantity': q, 'unit': u}


FRIED_RICE = [L('rice_cooked_g', 250, 'g'), L('egg', 2, 'count'), L('scallion_count', 2, 'count'), L('vegetable_oil', 2, 'tsp')]
BEEF_RICE = [L('beef_85_raw_g', 170, 'g'), L('onion_raw_g', 100, 'g'), L('rice_cooked_g', 250, 'g'), L('vegetable_oil', 2, 'tsp')]
SCENARIOS = [
    ('fits_any_meal', 'should plan', DEMO_PROFILE, 'Scallion egg fried rice', ['breakfast', 'lunch', 'dinner'], FRIED_RICE),
    ('fits_lunch_dinner', 'should plan', DEMO_PROFILE, 'Beef and onion rice', ['lunch', 'dinner'], BEEF_RICE),
    ('fits_standard_targets', 'should plan', STANDARD, 'Beef and onion rice', ['lunch', 'dinner'], BEEF_RICE),
    ('too_small', 'should drop', DEMO_PROFILE, 'Plain tomato salad', ['lunch', 'dinner'], [L('tomato_raw_g', 150, 'g')]),
    ('too_big', 'should drop', DEMO_PROFILE, 'Huge egg fried rice', ['lunch', 'dinner'],
     [L('rice_cooked_g', 2000, 'g'), L('egg', 10, 'count'), L('vegetable_oil', 15, 'tsp')]),
    ('over_budget', 'should drop', {**DEMO_PROFILE, 'prices': {'marinara_g': 1.0}}, 'Egg rice with marinara', ['lunch', 'dinner'],
     [L('rice_cooked_g', 200, 'g'), L('egg', 3, 'count'), L('marinara_g', 120, 'g')]),
]


def main():
    report = start('v1 prioritized dish scenarios', 'deterministic', '§12.3')
    rows = []
    with TemporaryDirectory() as folder, fixed_clock():
        for sid, expect, profile, name, types, lines in SCENARIOS:
            row = {'scenario': sid, 'expected': expect}
            for prioritized in (True, False):
                c = client(Path(folder) / f'{sid}-{prioritized}.db')
                save_profile(c, profile)
                preview = ok(c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': lines}))
                body = {'name': name, 'servings': 1, 'meal_types': types, 'minutes': 15, 'prioritized': prioritized,
                        'lines': [{k: l.get(k) for k in KEEP if l.get(k) is not None or k == 'source'} for l in preview['lines']]}
                dish = ok(c.post('/api/user-recipes', json=body))
                plan_profile = ok(c.get('/api/profile'))['profile']
                t0 = time.perf_counter()
                proposal = ok(c.post('/api/proposals', json={'profile': plan_profile, 'week_start': WEEK, 'timezone': TZ}))
                uses = sum(m['recipe_id'] == 'user:' + dish['id'] for m in proposal['meals'])
                row['prioritized' if prioritized else 'not_prioritized'] = {
                    'plan_passed': proposal['assessment']['passed'], 'meals_with_dish': uses,
                    'seconds': round(time.perf_counter() - t0, 3), 'per_serving': preview['per_serving']}
            p = row['prioritized']
            row['met'] = p['plan_passed'] and ((p['meals_with_dish'] > 0) if expect == 'should plan' else p['meals_with_dish'] == 0)
            rows.append(row)
            print(sid, expect, row['prioritized'], row['not_prioritized']['meals_with_dish'], row['met'], flush=True)
    report.update(method=__doc__.strip(), rows=rows, summary={
        'scenarios': len(rows), 'met': sum(r['met'] for r in rows),
        'planned_when_fits': f"{sum(r['prioritized']['meals_with_dish'] > 0 for r in rows if r['expected'] == 'should plan')}/{sum(r['expected'] == 'should plan' for r in rows)}",
        'dropped_when_breaks': f"{sum(r['prioritized']['meals_with_dish'] == 0 for r in rows if r['expected'] == 'should drop')}/{sum(r['expected'] == 'should drop' for r in rows)}",
        'all_plans_passed': all(r['prioritized']['plan_passed'] and r['not_prioritized']['plan_passed'] for r in rows),
        'priority_adds_meals': [(r['scenario'], r['not_prioritized']['meals_with_dish'], r['prioritized']['meals_with_dish']) for r in rows]})
    print(json.dumps(report['summary']))
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

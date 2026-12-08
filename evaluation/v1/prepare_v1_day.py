"""v1 review day for the meal-review packet (handoff §4.3): one real saved day that contains a user dish
and a logged off-plan item. Deterministic: temporary database, fixed clock, model and USDA off.

Steps: demo profile → save a prioritized home dish built from reviewed catalog lines → plan and approve
a search-only week → if today's plan doesn't already use the dish, switch one of today's meals to it with
the change-meal list (only when it fits, never "save anyway") → log a protein bar from Other food today.
The day exported is today (Wednesday 2026-12-09 under the fixed clock).

Output: artifacts/v1-review-day-20261208.json, read by evaluation/prepare_review_pack.py.
Run: python -m evaluation.v1.prepare_v1_day
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import (TODAY, TZ, WEEK, client, dish_from_catalog, finish, fixed_clock, ok,
                                  plan_and_approve, save_profile, start)
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-review-day-20261208.json'
DAY = 3  # Wednesday in the fixed week
DISH = ('Scallion egg fried rice', [('rice_cooked_g', 250, 'g'), ('egg', 2, 'count'), ('scallion_count', 2, 'count'),
                                    ('vegetable_oil', 2, 'tsp')])
# A protein bar on the Other food shelf; per-bar values typed as from its label (a fixture, not a real product).
BAR = {'id': 'bar', 'name': 'Protein bar', 'quantity': 3, 'unit': 'count', 'source': 'label', 'label_note': 'per bar',
       'nutrition_per_unit': {'kcal': 200, 'protein_g': 20, 'carbs_g': 22, 'fat_g': 7}}


def main():
    report = start('v1 review day (user dish + off-plan item)', 'deterministic', '§4.3 review pack')
    with TemporaryDirectory() as folder, fixed_clock():
        c = client(Path(folder) / 'day.db')
        save_profile(c, {**DEMO_PROFILE, 'pantry_other': [BAR]})
        status, saved, _ = dish_from_catalog(c, DISH[0], ['breakfast', 'lunch', 'dinner'], DISH[1], servings=1, prioritized=True)
        assert status == 200, saved
        dish_id = 'user:' + str(saved['id']) if not str(saved['id']).startswith('user:') else saved['id']
        profile = ok(c.get('/api/profile'))['profile']
        proposal, approved = plan_and_approve(c, profile)
        assert approved, proposal['assessment']
        week = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
        today = [m for m in week['meals'] if m['day'] == DAY]
        how = 'planned by the weekly search (prioritized)'
        if not any(m['recipe_id'] == dish_id for m in today):
            how = None
            for slot in ('dinner', 'lunch', 'breakfast'):
                opts = ok(c.post('/api/proposals/replace-options', json={'date': TODAY, 'meal': slot, 'plan_version': week['version'],
                                                                         'timezone': TZ, 'week_start': WEEK}))['options']
                mine = [o for o in opts if o['recipe_id'] == dish_id and o['group'] == 'mine']
                if not mine:
                    continue
                prop = ok(c.post('/api/proposals/replace-meal', json={'date': TODAY, 'meal': slot, 'plan_version': week['version'],
                                                                      'timezone': TZ, 'recipe_id': dish_id, 'accept_off_target': False}))
                assert prop.get('replacement_found'), prop
                ok(c.post(f"/api/proposals/{prop['id']}/approve", json={'confirm': True}))
                how = f'switched into today\'s {slot} from the change-meal list (group "mine", fits)'
                break
            assert how, 'the home dish does not fit any of today\'s meals'
            week = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
        extra = ok(c.post('/api/extra-logs', json={
            'date': TODAY, 'timezone': TZ, 'plan_version': week['version'], 'name': BAR['name'], 'amount': 1, 'unit': 'count',
            'nutrition': BAR['nutrition_per_unit'], 'source': 'label', 'take_other_id': 'bar', 'take_amount': 1, 'wants_adjust': False}))
        catalog = ok(c.get('/api/catalog'))
        recipes = {r['id']: r for r in catalog['recipes']}
        meals = sorted((m for m in week['meals'] if m['day'] == DAY), key=lambda m: ('breakfast', 'lunch', 'dinner').index(m['meal']))
        rows = []
        for m in meals:
            r = recipes[m['recipe_id']]
            rows.append({'meal': m['meal'], 'recipe_id': m['recipe_id'], 'title': r['title'], 'servings': m['servings'],
                         'user_dish': m['recipe_id'] == dish_id, 'minutes': r.get('minutes'),
                         'kcal': round(r['nutrition_per_serving']['kcal'] * m['servings']),
                         'protein_g': round(r['nutrition_per_serving']['protein_g'] * m['servings'], 1),
                         'ingredients': [{'amount': round(m['servings'] * i['quantity'] / r['source_servings'], 2), 'unit': i['unit'],
                                          'name': catalog['ingredients'].get(i['ingredient_id'], {}).get('name', i['ingredient_id'])}
                                         for i in r['ingredients']],
                         'source_url': r.get('source_url'), 'instructions': r.get('instructions', [])})
        target = profile['training_targets'] if DAY in profile['training_days'] else profile['rest_targets']
        report.update({
            'profile': 'scripts/seed_mobile_demo.py DEMO_PROFILE + one Other food item (protein bar)',
            'date': TODAY, 'day_type': 'training' if DAY in profile['training_days'] else 'rest', 'targets': target,
            'user_dish': {'id': dish_id, 'name': DISH[0], 'how_it_got_there': how},
            'meals': rows,
            'off_plan': {'name': BAR['name'], 'amount': '1 bar', 'kcal': BAR['nutrition_per_unit']['kcal'],
                         'protein_g': BAR['nutrition_per_unit']['protein_g'], 'source': 'values typed from its label; test values, not a real product',
                         'logged_id': extra.get('id') or (extra.get('log') or {}).get('id')},
            'totals': {'planned_kcal': sum(r['kcal'] for r in rows), 'with_off_plan_kcal': sum(r['kcal'] for r in rows) + BAR['nutrition_per_unit']['kcal'],
                       'planned_protein_g': round(sum(r['protein_g'] for r in rows), 1),
                       'with_off_plan_protein_g': round(sum(r['protein_g'] for r in rows) + BAR['nutrition_per_unit']['protein_g'], 1)},
        })
    print(finish(report, OUT))
    print(report['user_dish'], [(r['meal'], r['title'], r['servings']) for r in report['meals']], report['totals'])


if __name__ == '__main__':
    main()

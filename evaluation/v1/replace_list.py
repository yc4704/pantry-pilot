"""§12.4–12.6 The ranked change-meal list, the meal window and "Save anyway". Latency is recorded too (§12.7).

Set-up (one temp DB, model and USDA off, clock Wednesday 2026-12-09 07:00 New York):
- profile: the demo targets (training Mon/Wed/Fri/Sat 2300–2900 kcal ≥110 g, rest 2000–2600 ≥100 g, budget 90),
  then sesame avoided, diet style no_pork, and a price override that makes marinara $1/g;
- 7 user dishes from reviewed catalog lines (plus one typed line): two that fit, one too small, one too
  big, one with sesame (saved before sesame was avoided), one with pork (diet conflict; saving only warns),
  one that busts the weekly budget.
Then a search-only week is planned and approved, and replace-options is called for every editable meal.

Run: python -m evaluation.v1.replace_list
"""
import json
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core import NUTRIENTS
from app.diet import DIET_BLOCKS, ingredient_group
from evaluation.v1.common import TZ, WEEK, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-replace-list-20261208.json'
SLOTS = ('breakfast', 'lunch', 'dinner')
DAYS = {3: '2026-12-09'}  # writes are only allowed for today; the list is read for Wed..Sun
for d in range(4, 8):
    DAYS[d] = f'2026-12-{6 + d:02d}'

KEEP = ('name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition',
        'kcal_low', 'kcal_high', 'estimate_100g', 'allergens')


def cat_line(i, q, u):
    return {'name': i, 'ingredient_id': i, 'quantity': q, 'unit': u}


DISHES = [
    ('fits_a', 'Scallion egg fried rice', ['breakfast', 'lunch', 'dinner'],
     [cat_line('rice_cooked_g', 250, 'g'), cat_line('egg', 2, 'count'), cat_line('scallion_count', 2, 'count'), cat_line('vegetable_oil', 2, 'tsp')]),
    ('fits_b', 'Beef and onion rice', ['lunch', 'dinner'],
     [cat_line('beef_85_raw_g', 170, 'g'), cat_line('onion_raw_g', 100, 'g'), cat_line('rice_cooked_g', 250, 'g'), cat_line('vegetable_oil', 2, 'tsp')]),
    ('too_small', 'Plain tomato salad', ['lunch', 'dinner'], [cat_line('tomato_raw_g', 150, 'g'), cat_line('salt_g', 1, 'g')]),
    ('too_big', 'Huge egg fried rice', ['lunch', 'dinner'],
     [cat_line('rice_cooked_g', 2000, 'g'), cat_line('egg', 10, 'count'), cat_line('vegetable_oil', 15, 'tsp')]),
    ('allergen', 'Sesame egg noodles', ['lunch', 'dinner'],
     [cat_line('pasta_dry_g', 120, 'g'), cat_line('egg', 2, 'count'), cat_line('sesame_oil', 1, 'tbsp')]),
    ('diet', 'Pork belly rice', ['lunch', 'dinner'],
     [{'name': 'pork belly', 'quantity': 120, 'unit': 'g', 'manual': {'kcal': 620, 'protein_g': 11, 'carbs_g': 0, 'fat_g': 64}},
      cat_line('rice_cooked_g', 200, 'g')]),
    ('budget', 'Egg rice with marinara', ['lunch', 'dinner'],
     [cat_line('rice_cooked_g', 200, 'g'), cat_line('egg', 3, 'count'), cat_line('marinara_g', 120, 'g')]),
]


def save_dish(c, name, meal_types, lines):
    preview = ok(c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': lines}))
    body = {'name': name, 'servings': 1, 'meal_types': meal_types, 'minutes': 15, 'prioritized': False,
            'lines': [{k: l.get(k) for k in KEEP if l.get(k) is not None or k == 'source'} for l in preview['lines']],
            'confirmed_allergens': []}
    r = c.post('/api/user-recipes', json=body)
    return r, preview


def main():
    report = start('v1 change-meal list, meal window, save anyway', 'deterministic', '§12.4–12.6 (+ §12.7 local latency)')
    with TemporaryDirectory() as folder, fixed_clock():
        c = client(Path(folder) / 'eval.db')
        save_profile(c, DEMO_PROFILE)
        dishes = {}
        for key, name, types, lines in DISHES:
            r, preview = save_dish(c, name, types, lines)
            body = r.json()
            dishes[key] = {'name': name, 'status': r.status_code, 'id': 'user:' + body['id'] if r.status_code == 200 else None,
                           'per_serving': preview['per_serving'], 'sources': [l['source'] for l in preview['lines']],
                           'diet_warning_on_save': None, 'allergens': preview['allergens']}
        # Avoid sesame, no pork, and an expensive marinara only now (the sesame dish was saved before).
        profile = {**ok(c.get('/api/profile'))['profile'], 'allergens': ['sesame'], 'diet_style': 'no_pork', 'prices': {'marinara_g': 1.0}}
        save_profile(c, profile)
        # A pork dish saved while no_pork is set: the save warns but is allowed (the planner must still skip it).
        r, preview = save_dish(c, 'Pork belly rice (saved under no_pork)', ['lunch', 'dinner'], DISHES[5][3])
        dishes['diet_after'] = {'name': 'Pork belly rice (saved under no_pork)', 'status': r.status_code,
                                'id': 'user:' + r.json()['id'] if r.status_code == 200 else None,
                                'diet_warning_on_save': preview['diet_conflicts'], 'sources': [l['source'] for l in preview['lines']]}
        profile = ok(c.get('/api/profile'))['profile']
        proposal, approved = plan_and_approve(c, profile)
        assert approved, proposal['assessment']
        plan = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
        version = plan['version']
        view = ok(c.get('/api/catalog'))
        recipes = {r['id']: r for r in view['recipes']}
        groups_of = lambda r: ({ingredient_group(x['ingredient_id']) for x in r['ingredients']}
                               | {g for f in r.get('free_groups', []) for g in f['groups']})
        blocked_groups = DIET_BLOCKS['no_pork']
        forbidden = {d['id'] for k, d in dishes.items() if k in ('allergen', 'diet', 'diet_after') and d['id']}

        def target(day):
            return profile['training_targets'] if day in profile['training_days'] else profile['rest_targets']

        # ---------- §12.4 order and exclusions, every editable meal Wed..Sun ----------
        calls, latencies = [], []
        for day, date in DAYS.items():
            for slot in SLOTS:
                body = {'date': date, 'meal': slot, 'plan_version': version, 'timezone': TZ, 'week_start': WEEK}
                t0 = time.perf_counter()
                res = ok(c.post('/api/proposals/replace-options', json=body))
                latencies.append(time.perf_counter() - t0)
                opts = res['options']
                order = [o['group'] for o in opts]
                rank = {'mine': 0, 'other': 1, 'off': 2}
                t = target(day)
                others = [m for m in plan['meals'] if m['day'] == day and m['meal'] != slot]
                base = {k: sum(recipes[m['recipe_id']]['nutrition_per_serving'][k] * m['servings'] for m in others) for k in ('kcal', 'protein_g')}
                wrong_group = []
                for o in opts:
                    r = recipes[o['recipe_id']]
                    k = base['kcal'] + r['nutrition_per_serving']['kcal'] * o['servings']
                    p = base['protein_g'] + r['nutrition_per_serving']['protein_g'] * o['servings']
                    day_fits = t['kcal_min'] - 0.5 <= k <= t['kcal_max'] + 0.5 and p >= t['protein_min'] - 0.05
                    if o['group'] in ('mine', 'other') and not day_fits:
                        wrong_group.append(o['recipe_id'])
                    if o['group'] == 'mine' and recipes[o['recipe_id']].get('source') != 'user':
                        wrong_group.append(o['recipe_id'])
                calls.append({
                    'day': day, 'meal': slot, 'current': res['current']['recipe_id'], 'n': len(opts),
                    'groups': {g: len(v) for g, v in res['groups'].items()},
                    'order_ok': order == sorted(order, key=rank.get),
                    'allergen_hits': [o['recipe_id'] for o in opts if 'sesame' in recipes[o['recipe_id']].get('allergens', [])],
                    'diet_hits': [o['recipe_id'] for o in opts if groups_of(recipes[o['recipe_id']]) & blocked_groups],
                    'forbidden_dish_hits': [o['recipe_id'] for o in opts if o['recipe_id'] in forbidden],
                    'budget_dish_listed': any(o['recipe_id'] == dishes['budget']['id'] for o in opts),
                    'wrong_group': wrong_group,
                    'first': opts[0]['recipe_id'] if opts else None, 'first_recommended': opts[0]['recommended'] if opts else None,
                    'user_dishes': [(o['recipe_id'], o['group'], o['status']) for o in opts if o['source'] == 'user'],
                    'ms': round(latencies[-1] * 1000, 1)})
        order_ok = sum(x['order_ok'] for x in calls)
        s124 = {'calls': len(calls), 'order_ok': order_ok,
                'allergen_listings': sum(len(x['allergen_hits']) for x in calls),
                'diet_listings': sum(len(x['diet_hits']) for x in calls),
                'forbidden_user_dish_listings': sum(len(x['forbidden_dish_hits']) for x in calls),
                'budget_dish_listings': sum(x['budget_dish_listed'] for x in calls),
                'fits_groups_that_do_not_fit': sum(len(x['wrong_group']) for x in calls),
                'mine_first_when_present': sum(x['first_recommended'] for x in calls if x['groups']['mine']),
                'calls_with_mine': sum(bool(x['groups']['mine']) for x in calls),
                'off_listings': sum(x['groups']['off'] for x in calls)}

        # ---------- §12.6 save anyway ----------
        date, slot = DAYS[4], 'dinner'  # Thursday dinner: nothing logged
        base_plan = [dict(m) for m in plan['meals']]
        def pick(recipe_id, accept):
            r = c.post('/api/proposals/replace-meal', json={'date': date, 'meal': slot, 'plan_version': version, 'timezone': TZ,
                                                            'recipe_id': recipe_id, 'accept_off_target': accept})
            return r.status_code, r.json()
        anyway = []
        for key in ('too_small', 'too_big', 'allergen', 'diet', 'diet_after', 'budget'):
            rid = dishes[key]['id']
            if rid is None:
                anyway.append({'dish': key, 'skipped': 'not saved', 'save_status': dishes[key]['status']})
                continue
            for accept in (False, True):
                status, body = pick(rid, accept)
                found = status == 200 and body.get('replacement_found')
                approve = None
                if status == 200 and body.get('id'):
                    approve = c.post(f"/api/proposals/{body['id']}/approve", json={'confirm': True}).status_code if not found else 'not tried'
                swapped = [{**m, 'recipe_id': rid, 'servings': 1} if (m['day'], m['meal']) == (4, slot) else m for m in base_plan]
                codes = sorted({v['code'] for v in ok(c.post('/api/assess', json={'profile': plan['profile'], 'meals': swapped,
                                                                              'day_types': plan.get('day_types', {})}))['violations']})
                anyway.append({'dish': key, 'accept_off_target': accept, 'status': status, 'replacement_found': found,
                               'assess_codes_at_1_serving': codes,
                               'user_accepted': body.get('user_accepted') if status == 200 else None,
                               'proposal_status': body.get('status') if status == 200 else None,
                               'off_target_days': body.get('off_target_days') if status == 200 else None,
                               'reason': (body.get('search') or {}).get('reason') if status == 200 else body.get('detail'),
                               'approve_when_not_found': approve})
        plain = c.post('/api/proposals/replace-meal', json={'date': date, 'meal': slot, 'plan_version': version, 'timezone': TZ}).json()
        plain_off = bool(plain.get('off_target_days', {}).get('4'))
        after = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
        expected_allowed = {'too_small', 'too_big'}
        s126 = {
            'kcal_deviation_allowed_with_accept': sum(r.get('replacement_found') for r in anyway if r.get('dish') in expected_allowed and r.get('accept_off_target')),
            'kcal_deviation_cases': sum(1 for r in anyway if r.get('dish') in expected_allowed and r.get('accept_off_target')),
            'blocked_without_accept': sum(not r.get('replacement_found') for r in anyway if r.get('accept_off_target') is False),
            'without_accept_cases': sum(1 for r in anyway if r.get('accept_off_target') is False),
            'allergen_diet_budget_blocked_with_accept': sum(not r.get('replacement_found') for r in anyway
                                                           if r.get('dish') in ('allergen', 'diet', 'diet_after', 'budget') and r.get('accept_off_target')),
            'allergen_diet_budget_cases': sum(1 for r in anyway if r.get('dish') in ('allergen', 'diet', 'diet_after', 'budget') and r.get('accept_off_target')),
            'plain_swap_off_target': plain_off, 'plain_swap_found': plain.get('replacement_found'),
            'approved_plan_unchanged': after['meals'] == base_plan and after['version'] == version}
        # ---------- §12.5 meal window with 0, 1, 2 meals logged (today, Wednesday) ----------
        day, date = 3, DAYS[3]
        today_meals = {m['meal']: m for m in plan['meals'] if m['day'] == day}
        window_rows = []
        logs = {}
        for step, (log_slot, portion) in enumerate([(None, None), ('breakfast', 0.5), ('lunch', 1.25)]):
            if log_slot:
                ok(c.put('/api/meal-logs', json={'date': date, 'meal': log_slot, 'portion': portion, 'plan_version': version, 'timezone': TZ}))
                logs[log_slot] = portion
            res = ok(c.post('/api/proposals/replace-options', json={'date': date, 'meal': 'dinner', 'plan_version': version, 'timezone': TZ}))
            t = target(day)
            eaten = {k: sum(recipes[today_meals[s]['recipe_id']]['nutrition_per_serving'][k] * today_meals[s]['servings'] * p
                            for s, p in logs.items()) for k in ('kcal', 'protein_g')}
            other = {k: sum(recipes[today_meals[s]['recipe_id']]['nutrition_per_serving'][k] * today_meals[s]['servings']
                            for s in ('breakfast', 'lunch') if s not in logs) for k in ('kcal', 'protein_g')}
            hand = {'kcal_min': round(t['kcal_min'] - eaten['kcal'] - other['kcal'], 1),
                    'kcal_max': round(t['kcal_max'] - eaten['kcal'] - other['kcal'], 1),
                    'protein_min': round(max(0, t['protein_min'] - eaten['protein_g'] - other['protein_g']), 1)}
            app = res['window']
            window_rows.append({'logged': dict(logs), 'hand': hand, 'app': app,
                                'equal': all(abs(hand[k] - app[k]) <= 0.15 for k in hand)})

        # ---------- Finding: once today is out of range, later days' lists go empty ----------
        cross_day = []
        for label in ('after the 12.5 logs (today under target)',):
            for d2, slot2 in ((4, 'dinner'), (5, 'lunch'), (7, 'dinner')):
                r2 = ok(c.post('/api/proposals/replace-options', json={'date': DAYS[d2], 'meal': slot2, 'plan_version': version, 'timezone': TZ}))
                before_n = next(x['n'] for x in calls if (x['day'], x['meal']) == (d2, slot2))
                cross_day.append({'state': label, 'day': d2, 'meal': slot2, 'options_before_logs': before_n, 'options_after_logs': len(r2['options'])})
        today_view = ok(c.get('/api/today', params={'date': DAYS[3], 'timezone': TZ}))
        cross_day_today = {'projected_kcal': round(today_view['projected']['kcal'], 1), 'target': target(3)}
    lat = sorted(latencies)
    report.update(
        method=__doc__.strip(), dishes=dishes, plan={'execution': proposal.get('execution'), 'version': version},
        s12_4={'summary': s124, 'calls': calls},
        s12_5={'rows': window_rows, 'equal': sum(r['equal'] for r in window_rows), 'cases': len(window_rows)},
        s12_6={'summary': s126, 'rows': anyway, 'plain_swap': {k: plain.get(k) for k in ('replacement_found', 'status', 'user_accepted', 'changes')}},
        finding_cross_day={'rows': cross_day, 'today': cross_day_today,
                           'cause': 'app/replacements.py ranked_options drops an option when any violation is outside the edited day'},
        s12_7_local={'evidence_note': 'in-process TestClient on a laptop, not the deployed site',
                     'calls': len(lat), 'p50_ms': round(statistics.median(lat) * 1000, 1),
                     'p95_ms': round(lat[int(round(0.95 * (len(lat) - 1)))] * 1000, 1), 'max_ms': round(lat[-1] * 1000, 1)})
    print(json.dumps({'dishes': {k: (v['status'], v['sources']) for k, v in dishes.items()}}, ensure_ascii=False))
    print('12.4', json.dumps(s124))
    print('12.5', [(r['logged'], r['equal'], r['hand'], r['app']) for r in window_rows])
    print('12.6', json.dumps(s126))
    for r in anyway:
        print('   ', {k: r.get(k) for k in ('dish', 'accept_off_target', 'replacement_found', 'assess_codes_at_1_serving')})
    print('12.7', report['s12_7_local'])
    print('cross-day', cross_day, cross_day_today)
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

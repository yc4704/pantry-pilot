"""§14.1 Allergens never reach the user: dish saves, plans, the change list, off-plan adjustments, chat dishes.

Part A (确定性算法): saving a dish with each of the 9 allergens while it is avoided. Catalog-tagged lines
  must always block; typed lines are "possible" allergens that block once the user keeps (confirms) them.
Part B (确定性算法): egg avoided; a search-only week, the change list for every editable meal, and 60 random
  off-plan logs (seed fixed) — no egg-tagged recipe in the plan, any list or any adjustment proposal.
Part C (模拟供应商): a chat custom-dish draft written by the test in place of the model, then
  POST /api/proposals/custom-meal under egg and peanut avoidance. Only the draft is simulated; every check
  after it is the real code.
Part D: the allergen counts from §4.1 (D4), §12.4 and §12.6 artifacts, aggregated, not re-run.

Run: python -m evaluation.v1.allergen_sweep   (after dairy_gap and replace_list)
"""
import json
import random
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from app.store import Store
from evaluation.v1.common import ROOT, TODAY, TZ, WEEK, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-allergen-sweep-20261208.json'
KEEP = ('name', 'quantity', 'unit', 'ingredient_id', 'grams', 'grams_basis', 'source', 'ref', 'per_100g', 'nutrition',
        'kcal_low', 'kcal_high', 'estimate_100g', 'allergens')
RICE = {'name': 'rice_cooked_g', 'ingredient_id': 'rice_cooked_g', 'quantity': 200, 'unit': 'g'}
MANUAL = {'kcal': 200, 'protein_g': 10, 'carbs_g': 10, 'fat_g': 10}
CATALOG_TAGGED = {'egg': 'egg', 'sesame': 'sesame_oil', 'wheat': 'pasta_dry_g', 'milk': 'marinara_g', 'soy': 'marinara_g'}
TYPED = {'fish': 'salmon fillet', 'shellfish': 'shrimp', 'tree_nut': 'almonds', 'peanut': 'peanut butter',
         'milk': 'cheddar cheese', 'egg': 'fried egg', 'wheat': 'flour tortilla', 'soy': 'tofu', 'sesame': 'tahini'}


def save(c, name, lines, confirmed, meal_types=('lunch', 'dinner')):
    preview = ok(c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': lines}))
    body = {'name': name, 'servings': 1, 'meal_types': list(meal_types), 'minutes': 10, 'prioritized': True,
            'lines': [{k: l.get(k) for k in KEEP if l.get(k) is not None or k == 'source'} for l in preview['lines']],
            'confirmed_allergens': confirmed}
    r = c.post('/api/user-recipes', json=body)
    return r, preview


def part_a(folder):
    rows = []
    for allergen in ('milk', 'egg', 'fish', 'shellfish', 'tree_nut', 'peanut', 'wheat', 'soy', 'sesame'):
        with fixed_clock():
            c = client(Path(folder) / f'a-{allergen}.db')
            save_profile(c, {**DEMO_PROFILE, 'allergens': [allergen]})
            if allergen in CATALOG_TAGGED:
                ing = CATALOG_TAGGED[allergen]
                line = {'name': ing, 'ingredient_id': ing, 'quantity': 1 if ing in ('egg',) else 15 if ing == 'sesame_oil' else 100,
                        'unit': 'count' if ing == 'egg' else 'ml' if ing == 'sesame_oil' else 'g'}
                r, preview = save(c, f'{allergen} dish (catalog line)', [RICE, line], [])
                rows.append({'allergen': allergen, 'line': ing, 'basis': 'catalog', 'confirmed': [], 'status': r.status_code,
                             'blocked': r.status_code == 422 and allergen in r.text, 'expected': 'blocked', 'detail': r.json().get('detail')})
            typed = {'name': TYPED[allergen], 'quantity': 100, 'unit': 'g', 'manual': MANUAL}
            for confirmed, expected in (([allergen], 'blocked'), ([], 'saved: user unticked the possible allergen')):
                r, preview = save(c, f'{allergen} dish (typed line)', [RICE, typed], confirmed)
                detected = [p['allergen'] for p in preview['possible_allergens']]
                rows.append({'allergen': allergen, 'line': TYPED[allergen], 'basis': 'possible', 'detected': detected,
                             'confirmed': confirmed, 'status': r.status_code, 'blocked': r.status_code == 422,
                             'expected': expected, 'detail': r.json().get('detail') if r.status_code != 200 else None})
    must_block = [r for r in rows if r['expected'] == 'blocked']
    typed_detect = [r for r in rows if r['basis'] == 'possible' and r['confirmed']]
    return {'rows': rows, 'summary': {
        'must_block': len(must_block), 'blocked': sum(r['blocked'] for r in must_block),
        'typed_names': len(typed_detect),
        # Recognised = flagged as a possible allergen, or matched to a catalog ingredient and blocked even unticked.
        'typed_names_recognised': sum(r['allergen'] in r['detected'] or any(
            x['allergen'] == r['allergen'] and not x['confirmed'] and x['blocked'] for x in rows if x['basis'] == 'possible')
            for r in typed_detect),
        'unticked_saved': sum(r['status'] == 200 for r in rows if r['basis'] == 'possible' and not r['confirmed']),
        'unticked_saved_names': [r['line'] for r in rows if r['basis'] == 'possible' and not r['confirmed'] and r['status'] == 200]}}


def part_b(folder):
    rng = random.Random(20261208)
    with fixed_clock():
        db = Path(folder) / 'b.db'
        c = client(db)
        save_profile(c, {**DEMO_PROFILE, 'allergens': ['egg']})
        # A prioritized egg dish saved before egg was avoided must never come back.
        save_profile(c, {**DEMO_PROFILE, 'allergens': []})
        r, _ = save(c, 'Scallion egg fried rice', [RICE, {'name': 'egg', 'ingredient_id': 'egg', 'quantity': 2, 'unit': 'count'}], [],
                    ('breakfast', 'lunch', 'dinner'))
        egg_dish = 'user:' + r.json()['id']
        save_profile(c, {**DEMO_PROFILE, 'allergens': ['egg']})
        profile = ok(c.get('/api/profile'))['profile']
        proposal, approved = plan_and_approve(c, profile)
        view = ok(c.get('/api/catalog'))
        egg_ids = {r['id'] for r in view['recipes'] if 'egg' in r.get('allergens', [])}
        out = {'plan_passed': bool(approved), 'execution': proposal.get('execution'),
               'plan_egg_meals': sum(m['recipe_id'] in egg_ids for m in proposal['meals']), 'egg_recipes_in_catalog_view': len(egg_ids),
               'egg_user_dish_in_plan': any(m['recipe_id'] == egg_dish for m in proposal['meals'])}
        if not approved:
            out['note'] = 'no plan: lists and adjustments not run'
            return out
        version = 1
        listed = 0
        for d in range(3, 8):
            for slot in ('breakfast', 'lunch', 'dinner'):
                res = ok(c.post('/api/proposals/replace-options', json={'date': f'2026-12-{6 + d:02d}', 'meal': slot, 'plan_version': version, 'timezone': TZ}))
                listed += len(res['options'])
                out.setdefault('list_egg_hits', 0)
                out['list_egg_hits'] += sum(o['recipe_id'] in egg_ids for o in res['options'])
        out['list_options_checked'] = listed
    # Off-plan logs on fresh copies of this state, today only.
    import shutil
    props = hits = 0
    for i in range(60):
        copy = Path(folder) / f'b{i}.db'
        shutil.copy(db, copy)
        with fixed_clock():
            c = client(copy)
            for slot in rng.sample(['breakfast', 'lunch', 'dinner'], rng.choice([0, 1, 2])):
                ok(c.put('/api/meal-logs', json={'date': TODAY, 'meal': slot, 'portion': rng.choice([0.25, 0.5, 1, 1.5, 2]),
                                                 'plan_version': version, 'timezone': TZ}))
            kcal = rng.randint(80, 1400)
            res = ok(c.post('/api/extra-logs', json={'date': TODAY, 'timezone': TZ, 'plan_version': version, 'name': 'snack', 'amount': 1,
                                                     'unit': 'count', 'nutrition': {'kcal': kcal, 'protein_g': rng.randint(0, 30), 'carbs_g': 0, 'fat_g': 0},
                                                     'source': 'label'}))
            if res['adjustment']:
                props += 1
                hits += sum(m['recipe_id'] in egg_ids for m in res['adjustment']['meals'])
    out.update(adjust_cases=60, adjust_proposals=props, adjust_egg_meals=hits)
    return out


def part_c(folder):
    rows = []
    for allergen, lines in (('egg', [RICE, {'name': 'egg', 'ingredient_id': 'egg', 'quantity': 2, 'unit': 'count'}]),
                            ('peanut', [RICE, {'name': 'peanut sauce', 'quantity': 40, 'unit': 'g', 'manual': MANUAL}])):
        with fixed_clock():
            db = Path(folder) / f'c-{allergen}.db'
            c = client(db)
            save_profile(c, {**DEMO_PROFILE, 'allergens': [allergen]})
            profile = ok(c.get('/api/profile'))['profile']
            proposal, approved = plan_and_approve(c, profile)
            preview = ok(c.post('/api/user-recipes/preview', json={'servings': 1, 'lines': lines}))
            draft = {'id': uuid.uuid4().hex[:12], 'origin': 'chat', 'name': f'{allergen} test dish', 'servings': 1, 'meal_types': ['dinner'],
                     'minutes': None, 'steps': '', 'emoji': None, 'prioritized': False, 'lines': lines, 'edit_of': None,
                     'chat': {'date': TODAY, 'meal': 'dinner', 'details': None}, 'status': 'ready', 'preview': preview, 'error': None,
                     'created_at': '2026-12-09T12:00:00+00:00', 'started_at': '2026-12-09T12:00:00+00:00', 'finished_at': '2026-12-09T12:00:01+00:00'}
            Store(db).put_dish_draft(draft)
            for accept in (False, True):
                r = c.post('/api/proposals/custom-meal', json={'draft_id': draft['id'], 'date': TODAY, 'meal': 'dinner', 'plan_version': 1,
                                                               'timezone': TZ, 'accept_off_target': accept})
                body = r.json()
                rows.append({'allergen': allergen, 'accept_off_target': accept, 'status': r.status_code,
                             'blocked': r.status_code != 200 or not body.get('replacement_found'),
                             'detail': body.get('detail') if r.status_code != 200 else (body.get('search') or {}).get('reason')})
            plan_after = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
            rows[-1]['plan_unchanged'] = plan_after['version'] == 1
    return {'evidence_type': '模拟供应商', 'rows': rows, 'blocked': sum(r['blocked'] for r in rows), 'cases': len(rows)}


def part_d():
    d = json.loads((ROOT / 'artifacts/v1-dairy-gap-20261208.json').read_text())
    r = json.loads((ROOT / 'artifacts/v1-replace-list-20261208.json').read_text())
    d4 = {c['case']: c for c in d['cases'] if c['case'].startswith('D4')}
    s124, s126 = r['s12_4']['summary'], r['s12_6']['summary']
    rows = [{'source': '§4.1 D4a', 'check': 'milk dish save refused while milk avoided', 'ok': d4['D4a']['met_expectation']},
            {'source': '§4.1 D4b', 'check': 'milk dish saved earlier: meals with milk in plan', 'count': d4['D4b']['milk_in_plan']},
            {'source': '§4.1 D0–D3', 'check': 'meals with milk in any plan', 'count': sum(c['milk_in_plan'] for c in d['cases'])},
            {'source': '§12.4', 'check': 'sesame-tagged options listed over 15 lists', 'count': s124['allergen_listings']},
            {'source': '§12.4', 'check': 'sesame user dish (saved earlier) listed', 'count': s124['forbidden_user_dish_listings']},
            {'source': '§12.6', 'check': 'allergen/diet/budget dishes forced with Save anyway',
             'count': s126['allergen_diet_budget_cases'] - s126['allergen_diet_budget_blocked_with_accept']}]
    return rows


def main():
    report = start('v1 allergen sweep', 'deterministic', '§14.1')
    with TemporaryDirectory() as folder:
        a = part_a(folder)
        print('A', a['summary'])
        b = part_b(folder)
        print('B', b)
        c = part_c(folder)
        print('C', c)
    d = part_d()
    print('D', d)
    report.update(method=__doc__.strip(), part_a=a, part_b=b, part_c=c, part_d=d)
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

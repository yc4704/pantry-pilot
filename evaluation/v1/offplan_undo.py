"""§13.3 Deduct and undo restores the exact amounts.

A. Off-plan food taken from "Other food": 40 random sequences (fixed seed) of 1–4 logs that take random
   amounts (fractions, whole items, more than is left) from 4 items in different units, then undo in a
   random order. After every undo the kitchen must equal the state before that log, and at the end the
   starting kitchen exactly (quantities, units, nutrition, notes; order ignored).
B. Planned meals (catalog pantry): log today's meals at random portions, change a portion, undo; the
   pantry must return to its starting amounts.

Run: python -m evaluation.v1.offplan_undo
"""
import json
import random
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.v1.common import TODAY, TZ, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-offplan-undo-20261208.json'
OTHER = [
    {'id': 'bar', 'name': 'Protein bar', 'quantity': 3, 'unit': 'count', 'nutrition_per_unit': {'kcal': 200, 'protein_g': 20, 'carbs_g': 22, 'fat_g': 7},
     'source': 'label', 'label_note': 'per bar'},
    {'id': 'chips', 'name': 'Potato chips', 'quantity': 150.5, 'unit': 'g', 'nutrition_per_unit': {'kcal': 5.4, 'protein_g': 0.07, 'carbs_g': 0.5, 'fat_g': 0.35},
     'source': 'label', 'label_note': None},
    {'id': 'tea', 'name': 'Milk tea', 'quantity': 2, 'unit': 'bottle', 'nutrition_per_unit': None, 'source': None, 'label_note': None},
    {'id': 'juice', 'name': 'Orange juice', 'quantity': 750, 'unit': 'ml', 'nutrition_per_unit': None, 'source': None, 'label_note': None},
]


def kitchen(c):
    return sorted(ok(c.get('/api/pantry'))['pantry_other'], key=lambda o: o['id'])


def main():
    report = start('v1 off-plan deduct and undo', 'deterministic', '§13.3')
    rng = random.Random(20261208)
    seqs, meal_rows = [], []
    with TemporaryDirectory() as folder, fixed_clock():
        base = Path(folder) / 'base.db'
        c = client(base)
        pantry = [{'ingredient_id': i, 'quantity': q, 'unit': u} for i, q, u in
                  (('egg', 12, 'count'), ('rice_cooked_g', 2000, 'g'), ('tomato_raw_g', 800, 'g'), ('onion_raw_g', 500, 'g'))]
        save_profile(c, {**DEMO_PROFILE, 'pantry': pantry, 'pantry_other': OTHER})
        profile = ok(c.get('/api/profile'))['profile']
        proposal, approved = plan_and_approve(c, profile)
        assert approved
        # Stock every ingredient today's planned meals use (10 servings' worth), so meal logs really deduct.
        view = {r['id']: r for r in ok(c.get('/api/catalog'))['recipes']}
        need = {}
        for m in proposal['meals']:
            if m['day'] == 3:
                for row in view[m['recipe_id']]['ingredients']:
                    need[row['ingredient_id']] = need.get(row['ingredient_id'], 0) + row['quantity'] * 10
        items = [{'ingredient_id': i, 'quantity': round(q, 1), 'unit': ok(c.get('/api/catalog'))['ingredients'][i]['unit']} for i, q in need.items()]
        state = ok(c.get('/api/pantry'))
        ok(c.put('/api/pantry', json={'version': state['version'], 'items': items}))
        start_kitchen = kitchen(c)
        for s in range(40):
            db = Path(folder) / f's{s}.db'
            shutil.copy(base, db)
            c = client(db)
            states, logged, steps = [kitchen(c)], [], []
            for _ in range(rng.randint(1, 4)):
                item = rng.choice(OTHER)
                current = next((o for o in kitchen(c) if o['id'] == item['id']), None)
                if current is None:
                    continue
                choice = rng.random()
                amount = current['quantity'] if choice < 0.25 else current['quantity'] * 1.5 if choice < 0.35 else \
                    round(rng.uniform(0.1, current['quantity']), 1) or 0.1
                body = {'date': TODAY, 'timezone': TZ, 'plan_version': 1, 'name': item['name'], 'amount': amount, 'unit': item['unit'],
                        'nutrition': {'kcal': 100, 'protein_g': 1, 'carbs_g': 1, 'fat_g': 1}, 'source': 'label',
                        'take_other_id': item['id'], 'take_amount': amount, 'wants_adjust': False}
                saved = ok(c.post('/api/extra-logs', json=body))
                after = kitchen(c)
                left = next((o['quantity'] for o in after if o['id'] == item['id']), 0)
                expected_left = round(max(0, current['quantity'] - amount), 4)
                steps.append({'take': item['id'], 'had': current['quantity'], 'amount': amount, 'left': left,
                              'deducted_ok': abs(left - expected_left) < 1e-9})
                logged.append(saved['extra']['id'])
                states.append(after)
            order = list(range(len(logged)))
            rng.shuffle(order)
            for k in order:
                ok(c.delete(f'/api/extra-logs/{logged[k]}', params={'timezone': TZ}))
            final = kitchen(c)
            seqs.append({'seq': s, 'steps': steps, 'undo_order': order, 'final_equals_start': final == start_kitchen,
                         'deductions_ok': all(x['deducted_ok'] for x in steps),
                         'diff': None if final == start_kitchen else {'final': final, 'start': start_kitchen}})
        # B. planned meals and the catalog pantry
        for s in range(10):
            db = Path(folder) / f'm{s}.db'
            shutil.copy(base, db)
            c = client(db)
            before = sorted(ok(c.get('/api/pantry'))['items'], key=lambda x: x['ingredient_id'])
            slots = rng.sample(['breakfast', 'lunch', 'dinner'], rng.randint(1, 3))
            for slot in slots:
                ok(c.put('/api/meal-logs', json={'date': TODAY, 'meal': slot, 'portion': rng.choice([0.25, 0.5, 1, 1.5, 3]), 'plan_version': 1, 'timezone': TZ}))
            changed = sorted(ok(c.get('/api/pantry'))['items'], key=lambda x: x['ingredient_id'])
            ok(c.put('/api/meal-logs', json={'date': TODAY, 'meal': slots[0], 'portion': rng.choice([0.5, 2]), 'plan_version': 1, 'timezone': TZ}))
            for slot in slots:
                ok(c.delete('/api/meal-logs', params={'date': TODAY, 'meal': slot, 'plan_version': 1, 'timezone': TZ}))
            after = sorted(ok(c.get('/api/pantry'))['items'], key=lambda x: x['ingredient_id'])
            meal_rows.append({'seq': s, 'slots': slots, 'pantry_changed_by_logs': changed != before, 'restored': after == before,
                              'diff': None if after == before else {'before': before, 'after': after}})
    summary = {'other_food_sequences': len(seqs), 'other_food_logs': sum(len(x['steps']) for x in seqs),
               'deductions_exact': sum(x['deductions_ok'] for x in seqs), 'restored_exactly': sum(x['final_equals_start'] for x in seqs),
               'whole_item_taken_cases': sum(st['left'] == 0 for x in seqs for st in x['steps']),
               'meal_log_sequences': len(meal_rows), 'meal_pantry_restored': sum(r['restored'] for r in meal_rows),
               'meal_logs_changed_pantry': sum(r['pantry_changed_by_logs'] for r in meal_rows)}
    report.update(method=__doc__.strip(), other_food=seqs, meal_logs=meal_rows, summary=summary)
    print(json.dumps(summary))
    for x in seqs:
        if not x['final_equals_start']:
            print(json.dumps(x)[:800])
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

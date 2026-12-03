"""Offline audit of current data. Witnesses prove arithmetic feasibility only.

Run from project root: python -m research.data_foundation.audit_current
No network calls, no LLM, no changes to the application's catalog.
"""
import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

from app.core import SLOTS, assess, load_catalog, retrieve
from app.schemas import Meal, Profile
from evaluation.independent import score

OUT = Path(__file__).resolve().parent


def coverage(profile, catalog):
    recipes = retrieve(profile, catalog)
    slots = {slot: [r for r in recipes if slot in r['meal_types']] for slot in SLOTS}
    upper = {key: sum(max((4 * r['nutrition_per_serving'][key] for r in rs), default=0)
                      for rs in slots.values()) for key in ('kcal', 'protein_g')}
    return {'candidate_ids': [r['id'] for r in recipes],
            'slot_counts': {s: len(rs) for s, rs in slots.items()},
            'daily_kcal_upper_bound': upper['kcal'], 'daily_protein_upper_bound': upper['protein_g'],
            'bound_note': 'Separate optimistic upper bounds ignoring budget and joint nutrient constraints; current 4-serving cap.',
            'missing_slots': [s for s, rs in slots.items() if not rs],
            'cuisine_tag_match': bool(profile.cuisine_preference) and any(
                r.get('cuisine', '').lower() == profile.cuisine_preference.lower() for r in recipes)}


def find_repeated_day_witness(profile, catalog):
    scope = 'same three meals repeated seven days; no variety or complete-meal claim'
    base = {'scope': scope, 'globally_infeasible': None}
    if profile.pantry:
        return base | {'status': 'unsupported_pantry_for_this_audit'}
    recipes = retrieve(profile, catalog)
    choices = {}
    for slot in SLOTS:
        options = []
        for r in recipes:
            if slot not in r['meal_types']:
                continue
            cost = 0
            for row in r['ingredients']:
                price = profile.prices.get(row['ingredient_id'], catalog['ingredients'][row['ingredient_id']].get('price_per_unit'))
                if price is None:
                    cost = None
                    break
                cost += row['quantity'] / r['source_servings'] * price
            if cost is None:
                continue
            for n in range(1, 17):
                servings = n / 4
                options.append((r['id'], servings, r['nutrition_per_serving']['kcal'] * servings,
                                r['nutrition_per_serving']['protein_g'] * servings, cost * servings))
        choices[slot] = options
    best, best_key = None, None
    checked = 0
    for combo in itertools.product(*(choices[s] for s in SLOTS)):
        checked += 1
        weekly_cost = sum(c[4] for c in combo) * 7
        if weekly_cost > profile.budget + 1e-6:
            continue
        kcal, protein = sum(c[2] for c in combo), sum(c[3] for c in combo)
        if not profile.kcal_min - 1e-6 <= kcal <= profile.kcal_max + 1e-6 or protein < profile.protein_min - 1e-6:
            continue
        key = (round(weekly_cost, 8), sum(c[1] for c in combo))
        if best_key is None or key < best_key:
            best, best_key = combo, key
    if best is None:
        return base | {'status': 'no_witness_in_restricted_search', 'combinations_checked': checked}
    meals = [Meal(day=d, meal=slot, recipe_id=c[0], servings=c[1])
             for d in range(1, 8) for slot, c in zip(SLOTS, best)]
    assessment = assess(profile, meals, catalog)
    assert assessment['passed'], assessment
    serialized = [m.model_dump() for m in meals]
    independent = score(profile.model_dump(), serialized, catalog)
    assert independent['all_constraints_met'], independent
    return base | {'status': 'witness_found', 'combinations_checked': checked,
                   'meals': serialized, 'assessment': assessment, 'independent_metrics': independent}


def main():
    catalog = load_catalog()
    original = json.loads(Path('evaluation/profiles.json').read_text(encoding='utf-8'))
    added = [
        {'id': 'no_milk', 'profile': {'allergens': ['milk']}},
        {'id': 'no_soy', 'profile': {'allergens': ['soy']}},
        {'id': 'no_milk_or_soy', 'profile': {'allergens': ['milk', 'soy']}},
    ]
    rows = []
    for row in original + added:
        p = Profile(**row['profile'])
        result = {'id': row['id'], 'profile': p.model_dump(), 'coverage': coverage(p, catalog),
                  'witness': find_repeated_day_witness(p, catalog)}
        rows.append(result)
        print(row['id'], result['coverage']['slot_counts'], result['witness']['status'],
              result['witness'].get('assessment', {}).get('estimated_purchase_cost'), flush=True)
    report = {'catalog_sha256': hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest(),
              'source_record_count': len(catalog['recipes']),
              'current_computable_count': sum(r.get('quantities_complete') is not False for r in catalog['recipes']),
              'source_serving_kcal': {r['id']: r['nutrition_per_serving']['kcal'] for r in catalog['recipes']},
              'cuisine_labels': dict(Counter(r.get('cuisine', 'unknown') for r in catalog['recipes'])),
              'ingredient_count': len(catalog['ingredients']),
              'caveats': ['All prices are scenario values.', 'Witnesses deliberately allow seven-day repetition.',
                          'A matching cuisine tag is not proof of cultural authenticity.',
                          'No new recipe raw data downloaded; network approval was declined.',
                          'Search misses do not establish global infeasibility.',
                          'Independent scorer shares source labels and only cross-checks arithmetic.'],
              'profiles': rows}
    (OUT / 'coverage_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    with (OUT / 'coverage_summary.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['profile', 'breakfast_options', 'lunch_options', 'dinner_options', 'kcal_upper_bound', 'protein_upper_bound', 'witness_status', 'scenario_cost'])
        for r in rows:
            c, w = r['coverage'], r['witness']
            writer.writerow([r['id'], *(c['slot_counts'][s] for s in SLOTS), c['daily_kcal_upper_bound'],
                             c['daily_protein_upper_bound'], w['status'], w.get('assessment', {}).get('estimated_purchase_cost')])


if __name__ == '__main__':
    main()

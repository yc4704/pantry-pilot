"""Offline coverage/search diagnosis. Does not change production rules or targets."""
import argparse
from collections import Counter
import hashlib
from itertools import product
import json
from pathlib import Path
import sys
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core import load_catalog, retrieve, assess, SLOTS
from app.agent import shortlist
from app.quality import portion_options, meal_energy_ok, family
from app.practical import repair_week
from app.schemas import Profile
from evaluation.independent import score, practical_score

TARGETS = [(1700, 2300, 90), (1800, 2400, 90), (2000, 2600, 100), (2300, 2900, 110)]


def coverage(profile, catalog, candidates):
    slots = {s: [] for s in SLOTS}
    for recipe in candidates:
        for portion in portion_options(recipe, catalog):
            for slot in recipe['meal_types']:
                if meal_energy_ok(profile, recipe, portion, slot):
                    slots[slot].append({'id': recipe['id'], 'title': recipe['title'], 'portion': portion,
                        'family': family(recipe, catalog),
                        'kcal': recipe['nutrition_per_serving']['kcal'] * portion,
                        'protein': recipe['nutrition_per_serving']['protein_g'] * portion})
    maximum = None
    protein_max = None
    feasible, usable = 0, {s: set() for s in SLOTS}
    for choices in product(*(slots[s] for s in SLOTS)):
        if len({o['family'] for o in choices}) != 3:
            continue
        kcal = sum(o['kcal'] for o in choices)
        protein = sum(o['protein'] for o in choices)
        if maximum is None or kcal > maximum['kcal']:
            maximum = {'kcal': kcal, 'protein': protein, 'choices': choices}
        if profile.kcal_min - 1e-6 <= kcal <= profile.kcal_max + 1e-6:
            if protein_max is None or protein > protein_max['protein']:
                protein_max = {'kcal': kcal, 'protein': protein, 'choices': choices}
            if protein >= profile.protein_min - 1e-6:
                feasible += 1
                for slot, option in zip(SLOTS, choices):
                    usable[slot].add(option['id'])
    return {'eligible_recipes_by_slot': {s: len({o['id'] for o in options}) for s, options in slots.items()},
            'portion_options_by_slot': {s: len(options) for s, options in slots.items()},
            'feasible_day_portion_combinations': feasible,
            'recipes_in_feasible_days': {s: sorted(ids) for s, ids in usable.items()},
            'maximum_day_energy': maximum, 'maximum_protein_in_energy_range': protein_max}


def run(budget=75, max_minutes=None, suffix='latest'):
    catalog = load_catalog()
    revision = subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    result = {'code_base': revision, 'model_calls': 0,
              'code_sha256': {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                              for name in ('app/practical.py', 'app/core.py', 'app/quality.py', 'app/checkins.py')},
              'catalog_sha256': hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest(),
              'assumptions': {'budget': budget, 'prices': 'existing scenario prices', 'max_minutes': max_minutes,
                              'pantry': [], 'allergens': [], 'cuisine_preference': '',
                              'targets': TARGETS, 'seed_plan': 'empty draft; isolates deterministic search'},
              'limits': 'Not a reproduction of unknown teammate inputs or GLM output. No targets, portion bounds or variety rules relaxed.',
              'cases': []}
    path = ROOT / f'artifacts/screenshot-targets-{suffix}.json'
    for low, high, protein in TARGETS:
        profile = Profile(budget=budget, kcal_min=low, kcal_max=high, protein_min=protein, max_minutes=max_minutes)
        for pool, candidates in [('shortlist', shortlist(profile, catalog)), ('full_catalog', retrieve(profile, catalog))]:
            started = time.perf_counter()
            cover = coverage(profile, catalog, candidates)
            meals, event = repair_week(profile, [], catalog, candidates)
            assessment = assess(profile, meals, catalog)
            raw = [m.model_dump() for m in meals]
            independent = score(profile.model_dump(), raw, catalog)
            practical = practical_score(profile.model_dump(), raw, catalog)
            if assessment['passed']:
                assert independent['all_constraints_met'] and practical['practical_checks_met']
            case = {'target': [low, high, protein], 'pool': pool, 'candidate_count': len(candidates),
                    'candidate_ids': [r['id'] for r in candidates], 'profile': profile.model_dump(),
                    'coverage': cover, 'passed': assessment['passed'], 'search': event,
                    'seconds': round(time.perf_counter()-started, 3), 'meals': raw,
                    'days': assessment['days'], 'cost': assessment['estimated_purchase_cost'] if meals else None,
                    'violations': dict(Counter(v['code'] for v in assessment['violations'])),
                    'independent': independent, 'practical': practical}
            result['cases'].append(case)
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'target': case['target'], 'pool': pool, 'candidates': len(candidates),
                'feasible_days': cover['feasible_day_portion_combinations'], 'passed': case['passed'],
                'cost': case['cost'], 'reason': event['reason'], 'seconds': case['seconds']}, ensure_ascii=True), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--budget', type=float, default=75)
    parser.add_argument('--max-minutes', type=int)
    parser.add_argument('--suffix', default='latest')
    args = parser.parse_args()
    run(args.budget, args.max_minutes, args.suffix)

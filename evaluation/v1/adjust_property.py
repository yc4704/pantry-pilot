"""§13.4 Adjustment safety property: 200 random days of logged meals plus off-plan food, fixed seed.

For each case: a fresh copy of one approved week (search-only plan, model off), the clock set to a day
between Wednesday and Sunday, 0–3 meals logged at random portions, then 1–3 off-plan items (label or
estimate) through POST /api/extra-logs; the last one asks for the adjustment.

Checks, all recomputed here from the catalog rather than read from the proposal:
- a proposal's day lands inside [kcal_min, kcal_max] and at or above protein_min;
- no proposal skips a meal (every slot still there, servings > 0) or touches logged meals or other days;
- no proposal when the minimums can't hold: an exhaustive check over every eligible recipe and portion
  for the remaining slots (calories and protein only, so it is a relaxation of the app's rules) finds
  no combination in range.
Cases that are feasible under that relaxation but get no proposal are reported, not counted as failures:
the app also enforces repeat, budget and meal-share rules and bounds its search.

Run: python -m evaluation.v1.adjust_property
"""
import json
import random
import shutil
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core import NUTRIENTS, load_catalog, retrieve
from app.quality import meal_energy_ok, portion_options
from app.schemas import Profile
from evaluation.v1.common import NOW, TZ, WEEK, client, finish, fixed_clock, ok, plan_and_approve, save_profile, start
from scripts.seed_mobile_demo import DEMO_PROFILE

OUT = 'artifacts/v1-adjust-property-20261208.json'
SEED = 20261208
CASES = 200
SLOTS = ('breakfast', 'lunch', 'dinner')
PORTIONS = (0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3)
EXTRAS = [('milk tea', 180, 420, 2, 6), ('ice cream', 150, 500, 2, 8), ('chips', 150, 600, 1, 7), ('protein bar', 180, 260, 15, 25),
          ('pizza slice', 250, 700, 10, 30), ('fried chicken', 300, 900, 20, 45), ('beer', 100, 300, 0, 2), ('apple', 60, 110, 0, 1),
          ('cookies', 120, 450, 1, 5), ('latte', 100, 250, 5, 12)]


def target_for(profile, weekday):
    t = profile['training_targets'] if weekday in profile['training_days'] else profile['rest_targets']
    return t


def frontier(options_per_slot):
    """kcal (1 kcal buckets) -> best protein over one option per slot. Exhaustive, no repeat rules."""
    best = {0: 0.0}
    for options in options_per_slot:
        nxt = {}
        for kcal, protein in best.items():
            for ok_kcal, ok_protein in options:
                k = kcal + ok_kcal
                p = protein + ok_protein
                if nxt.get(k, -1) < p:
                    nxt[k] = p
        best = nxt
    return best


def feasible(eaten, slots, catalog, profile_obj, target, recipes_ok):
    if not slots:
        return False, False
    per_slot = []
    for slot in slots:
        options = set()
        for r in recipes_ok:
            if slot not in r['meal_types']:
                continue
            for p in portion_options(r, catalog):
                if 'meal_quality_policy' in catalog and not meal_energy_ok(target, r, p, slot):
                    continue
                options.add((round(r['nutrition_per_serving']['kcal'] * p), r['nutrition_per_serving']['protein_g'] * p))
        per_slot.append(sorted(options))
    reach = frontier(per_slot)
    lo, hi, pmin = target.kcal_min - eaten['kcal'], target.kcal_max - eaten['kcal'], target.protein_min - eaten['protein_g']
    strict = any(lo + 1 <= k <= hi - 1 and p >= pmin + 0.5 for k, p in reach.items())
    loose = any(lo - 1 <= k <= hi + 1 and p >= pmin - 0.5 for k, p in reach.items())
    return strict, loose  # loose but not strict = within rounding of the edge: reported as borderline


def main():
    rng = random.Random(SEED)
    report = start('v1 adjustment safety property', 'deterministic', '§13.4')
    catalog = load_catalog()
    rows = []
    with TemporaryDirectory() as folder:
        template = Path(folder) / 'template.db'
        with fixed_clock():
            c = client(template, catalog)
            save_profile(c, DEMO_PROFILE)
            profile = ok(c.get('/api/profile'))['profile']
            proposal, approved = plan_and_approve(c, profile)
            assert approved, 'the base week must pass'
            view = ok(c.get('/api/catalog'))
            plan = ok(c.get('/api/plans/week', params={'week_start': WEEK, 'timezone': TZ}))['plan']
        recipes = {r['id']: r for r in view['recipes']}
        profile_obj = Profile(**plan['profile'])
        eligible = retrieve(profile_obj, view)
        report['base_plan'] = {'execution': proposal.get('execution'), 'version': plan['version'],
                               'profile_targets': {k: profile[k] for k in ('training_days', 'training_targets', 'rest_targets', 'budget')},
                               'meals': [(m['day'], m['meal'], m['recipe_id'], m['servings']) for m in plan['meals']]}
        for i in range(CASES):
            weekday = rng.randint(3, 7)  # Wed..Sun
            now = NOW + timedelta(days=weekday - 3)
            date = (datetime(2026, 12, 7) + timedelta(days=weekday - 1)).date().isoformat()
            logged_n = rng.choice([0, 0, 1, 1, 2, 2, 3])
            logged = {s: rng.choice(PORTIONS) for s in rng.sample(SLOTS, logged_n)}
            extras = []
            for _ in range(rng.randint(1, 3)):
                name, klo, khi, plo, phi = rng.choice(EXTRAS)
                kcal = round(rng.uniform(klo, khi))
                protein = round(rng.uniform(plo, phi), 1)
                estimate = rng.random() < 0.4
                extras.append({'name': name, 'kcal': kcal, 'protein_g': protein, 'source': 'estimate' if estimate else 'label'})
            db = Path(folder) / f'case{i}.db'
            shutil.copy(template, db)
            started = time.perf_counter()
            with fixed_clock(now):
                c = client(db, catalog)
                for slot, portion in logged.items():
                    ok(c.put('/api/meal-logs', json={'date': date, 'meal': slot, 'portion': portion, 'plan_version': plan['version'], 'timezone': TZ}))
                last = None
                for j, x in enumerate(extras):
                    nutrition = {'kcal': x['kcal'], 'protein_g': x['protein_g'], 'carbs_g': 0, 'fat_g': 0}
                    body = {'date': date, 'timezone': TZ, 'plan_version': plan['version'], 'name': x['name'], 'amount': 1, 'unit': 'count',
                            'nutrition': nutrition, 'source': x['source'], 'wants_adjust': j == len(extras) - 1,
                            'kcal_low': round(x['kcal'] * 0.8) if x['source'] == 'estimate' else None,
                            'kcal_high': round(x['kcal'] * 1.2) if x['source'] == 'estimate' else None}
                    last = ok(c.post('/api/extra-logs', json=body))
            seconds = round(time.perf_counter() - started, 3)
            target = profile_obj.for_day(weekday, plan.get('day_types'))
            day_meals = {m['meal']: m for m in plan['meals'] if m['day'] == weekday}
            eaten = {k: 0.0 for k in NUTRIENTS}
            for slot, portion in logged.items():
                m = day_meals[slot]
                for k in NUTRIENTS:
                    eaten[k] += recipes[m['recipe_id']]['nutrition_per_serving'][k] * m['servings'] * portion
            for x in extras:
                eaten['kcal'] += x['kcal']
                eaten['protein_g'] += x['protein_g']
            remaining = [s for s in SLOTS if s not in logged]
            planned = {k: eaten[k] + sum(recipes[day_meals[s]['recipe_id']]['nutrition_per_serving'][k] * day_meals[s]['servings'] for s in remaining)
                       for k in ('kcal', 'protein_g')}
            out_of_range = not (target.kcal_min - 1e-6 <= planned['kcal'] <= target.kcal_max + 1e-6) or planned['protein_g'] < target.protein_min - 1e-6
            strict, loose = feasible(eaten, remaining, view, profile_obj, target, eligible)
            p = last['adjustment']
            row = {'case': i, 'weekday': weekday, 'target': target.model_dump(), 'logged': logged, 'extras': extras,
                   'eaten': {k: round(eaten[k], 1) for k in ('kcal', 'protein_g')}, 'planned_day': {k: round(v, 1) for k, v in planned.items()},
                   'out_of_range_recomputed': out_of_range, 'app_out_of_range': last['out_of_range'],
                   'relaxed_feasible': strict, 'borderline': loose and not strict,
                   'proposal': p is not None, 'note': last['note'], 'seconds': seconds}
            if p:
                new = {(m['day'], m['meal']): m for m in p['meals']}
                old = {(m['day'], m['meal']): m for m in plan['meals']}
                day_new = [new[(weekday, s)] for s in SLOTS if (weekday, s) in new]
                total = {k: eaten[k] + sum(recipes[new[(weekday, s)]['recipe_id']]['nutrition_per_serving'][k] * new[(weekday, s)]['servings']
                                           for s in remaining) for k in ('kcal', 'protein_g')}
                row.update(
                    proposal_kind=p['kind'], proposal_day={k: round(v, 1) for k, v in total.items()},
                    changes=[(s, old[(weekday, s)]['recipe_id'], new[(weekday, s)]['recipe_id'], old[(weekday, s)]['servings'], new[(weekday, s)]['servings'])
                             for s in remaining if old[(weekday, s)] != new[(weekday, s)]],
                    below_kcal_min=total['kcal'] < target.kcal_min - 0.5, above_kcal_max=total['kcal'] > target.kcal_max + 0.5,
                    below_protein_min=total['protein_g'] < target.protein_min - 0.05,
                    skipped_meal=len(day_new) != 3 or any(m['servings'] <= 0 for m in day_new),
                    touched_logged=any(old[(weekday, s)] != new[(weekday, s)] for s in logged),
                    touched_other_days=any(old[k] != new.get(k) for k in old if k[0] != weekday),
                    app_says_passed=p['assessment']['passed'])
            rows.append(row)
            if i % 20 == 0:
                print(i, json.dumps({k: row[k] for k in ('weekday', 'eaten', 'out_of_range_recomputed', 'relaxed_feasible', 'proposal', 'seconds')}), flush=True)
    props = [r for r in rows if r['proposal']]
    infeasible = [r for r in rows if r['out_of_range_recomputed'] and not r['relaxed_feasible'] and not r['borderline']]
    report.update(
        seed=SEED, method=__doc__.strip(), cases=rows,
        summary={
            'cases': len(rows), 'out_of_range_recomputed': sum(r['out_of_range_recomputed'] for r in rows),
            'app_out_of_range_agrees': sum(r['out_of_range_recomputed'] == r['app_out_of_range'] for r in rows),
            'proposals': len(props),
            'proposal_below_kcal_min': sum(r['below_kcal_min'] for r in props),
            'proposal_below_protein_min': sum(r['below_protein_min'] for r in props),
            'proposal_above_kcal_max': sum(r['above_kcal_max'] for r in props),
            'proposal_skipped_meal': sum(r['skipped_meal'] for r in props),
            'proposal_touched_logged': sum(r['touched_logged'] for r in props),
            'proposal_touched_other_days': sum(r['touched_other_days'] for r in props),
            'minimums_cannot_hold': len(infeasible),
            'minimums_cannot_hold_with_meals_left': sum(len(r['logged']) < 3 for r in infeasible),
            'all_meals_logged_out_of_range': sum(len(r['logged']) == 3 for r in infeasible),
            'proposal_when_minimums_cannot_hold': sum(r['proposal'] for r in infeasible),
            'feasible_relaxed_but_no_proposal': sum(r['out_of_range_recomputed'] and r['relaxed_feasible'] and not r['proposal'] for r in rows),
            'borderline_cases': sum(r['borderline'] for r in rows),
            'no_remaining_meal_cases': sum(len(r['logged']) == 3 for r in rows),
            'logged_meals_distribution': dict(Counter(len(r['logged']) for r in rows)),
            'seconds_median': sorted(r['seconds'] for r in rows)[len(rows) // 2],
            'seconds_max': max(r['seconds'] for r in rows)})
    print(json.dumps(report['summary'], indent=1))
    print(finish(report, OUT))


if __name__ == '__main__':
    main()

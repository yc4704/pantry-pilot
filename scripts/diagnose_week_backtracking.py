"""Diagnostic-only alternate search; positive witnesses are independently checked."""
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core import load_catalog, retrieve, assess, SLOTS
from app.agent import shortlist
from app.practical import _day_options
from app.schemas import Profile, Meal
from evaluation.independent import score, practical_score


def search(profile, catalog, candidates, limit=200000):
    days, eligible = _day_options(profile, catalog, candidates)
    # Empty pantry in these diagnostics means day costs are additive.
    assert not profile.pantry
    policy = catalog['meal_quality_policy']
    nodes, memo = 0, {}
    def visit(chosen, counts, families, cost):
        nonlocal nodes
        nodes += 1
        if nodes > limit:
            return None
        if len(chosen) == 7:
            return chosen
        tail = tuple(tuple(o['family'] for o in d['choices']) for d in chosen[-policy['consecutive_slot_limit']:])
        state = (tuple(sorted(counts.items())), tail)
        if cost >= memo.get(state, float('inf')) - 1e-9:
            return None
        memo[state] = cost
        options = []
        for row in days:
            opts = row['choices']
            if any(counts[o['id']] >= 4 for o in opts):
                continue
            if any(families[o['family']] >= 4 for o in opts[1:]):
                continue
            if len(tail) >= 2 and any(tail[-1][i] == tail[-2][i] == o['family'] for i,o in enumerate(opts)):
                continue
            if cost + row['gross'] > profile.budget + 1e-6:
                continue
            options.append(row)
        options.sort(key=lambda row: (sum(counts[o['id']] for o in row['choices']), row['gross'], row['quality']))
        for row in options:
            result = visit(chosen+[row], counts + Counter(o['id'] for o in row['choices']),
                           families + Counter(o['family'] for o in row['choices'][1:]), cost+row['gross'])
            if result is not None:
                return result
            if nodes > limit:
                break
        return None
    chosen = visit([], Counter(), Counter(), 0)
    meals = [Meal(day=d, meal=slot, recipe_id=o['id'], servings=o['portion'])
             for d,row in enumerate(chosen or [], 1) for slot,o in zip(SLOTS,row['choices'])]
    raw = [m.model_dump() for m in meals]
    assessment = assess(profile, meals, catalog)
    independent, practical = score(profile.model_dump(), raw, catalog), practical_score(profile.model_dump(), raw, catalog)
    if chosen:
        assert assessment['passed'] and independent['all_constraints_met'] and practical['practical_checks_met']
    return {'found': bool(chosen), 'nodes': nodes, 'node_limit': limit, 'daily_options': len(days),
            'meals': raw, 'days': assessment['days'], 'cost': assessment['estimated_purchase_cost'] if chosen else None,
            'independent': independent, 'practical': practical,
            'limit_note': 'Retains existing compressed day options; a negative result is not proof of global infeasibility.'}


if __name__ == '__main__':
    catalog = load_catalog()
    rows = []
    for minutes in (None, 30):
        profile = Profile(budget=75, kcal_min=1800, kcal_max=2400, protein_min=90, max_minutes=minutes)
        for pool in ('shortlist', 'full_catalog'):
            start = time.perf_counter()
            candidates = shortlist(profile,catalog) if pool == 'shortlist' else retrieve(profile,catalog)
            row = {'pool':pool, 'profile':profile.model_dump(), **search(profile,catalog,candidates)}
            row['seconds'] = round(time.perf_counter()-start, 3)
            rows.append(row)
            (ROOT/'artifacts/screenshot-targets-backtracking.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({k:v for k,v in row.items() if k in ('pool','found','nodes','daily_options','cost','seconds')} | {'max_minutes':minutes}),flush=True)

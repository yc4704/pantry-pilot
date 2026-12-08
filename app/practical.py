"""Bounded recipe/portion repair. A failed search is not proof of infeasibility.

GLM provides the draft; this tool searches existing, filtered recipes only.
It never changes user targets, nutrition labels, or the source recipe quantities.
"""
from collections import Counter
from itertools import product

from .core import SLOTS, assess, restriction_errors, retrieve
from .diet import dislike_matches, disliked_in
from .quality import family, meal_energy_ok, portion_options, portion_rule
from .schemas import Meal

PRIORITY_BONUS = 0.75  # per meal: a prioritized user dish outranks portion fine-tuning, never the checks
DISLIKE_COST = 1.0  # per disliked food in a meal, when the week can only be built with one


def _day_options(profile, catalog, candidates):
    stock = {p.ingredient_id: p.quantity for p in profile.pantry}
    prices = {k: profile.prices.get(k, v.get('price_per_unit')) for k, v in catalog['ingredients'].items()}
    options = {slot: [] for slot in SLOTS}
    allowed = [r for r in candidates if not restriction_errors(r, profile, catalog)]
    dislikes = dislike_matches(profile, catalog)
    for recipe in allowed:
        rule = portion_rule(recipe, catalog)
        disliked = len(disliked_in(recipe, profile, catalog, dislikes))
        for portion in portion_options(recipe, catalog):
            needs = {row['ingredient_id']: row['quantity'] * portion / recipe['source_servings'] for row in recipe['ingredients']}
            # Retain unknown-price recipes only if inventory could cover this portion;
            # the cumulative purchase check below remains authoritative.
            if any(prices[k] is None and v > stock.get(k, 0) for k, v in needs.items()):
                continue
            for slot in recipe['meal_types']:
                if not meal_energy_ok(profile, recipe, portion, slot):
                    continue
                options[slot].append({'id': recipe['id'], 'portion': portion, 'needs': needs,
                    'family': family(recipe, catalog), 'kcal': recipe['nutrition_per_serving']['kcal'] * portion,
                    'protein': recipe['nutrition_per_serving']['protein_g'] * portion,
                    'deviation': abs(portion - rule['preferred']) - (PRIORITY_BONUS if recipe.get('prioritized') else 0)
                                 + DISLIKE_COST * disliked})
    eligible = {s: len({o['id'] for o in opts}) for s, opts in options.items()}
    if any(not opts for opts in options.values()):
        return [], eligible
    # Preserve two portion allocations per recipe triple, rather than many near-identical days.
    triples = {}
    for choices in product(*(options[s] for s in SLOTS)):
        ids = tuple(o['id'] for o in choices)
        if len({o['family'] for o in choices}) < 3:
            continue
        kcal = sum(o['kcal'] for o in choices)
        if not profile.kcal_min - 1e-6 <= kcal <= profile.kcal_max + 1e-6:
            continue
        if sum(o['protein'] for o in choices) < profile.protein_min - 1e-6:
            continue
        needs = Counter()
        for o in choices:
            needs.update(o['needs'])
        gross = sum(v * (prices[k] or 0) for k, v in needs.items())
        quality = sum(o['deviation'] for o in choices)
        quality += abs(kcal - (profile.kcal_min + profile.kcal_max) / 2) / 1000
        candidate = {'choices': choices, 'needs': dict(needs), 'gross': gross, 'quality': quality}
        group = triples.setdefault(ids, [])
        group.append(candidate)
        group.sort(key=lambda row: (row['quality'], row['gross']))
        del group[2:]
    days = [row for group in triples.values() for row in group]
    return days, eligible


def _backtrack(profile, catalog, by_day, stock, prices, node_limit=5000, scan_limit=500000):
    """Recover discarded beam paths with diverse, low-cost choices and explicit work limits."""
    policy = catalog['meal_quality_policy']
    nodes, scans, visited = 0, 0, set()
    def visit(chosen, counts, families, demand):
        nonlocal nodes, scans
        nodes += 1
        if nodes > node_limit or scans >= scan_limit:
            return None
        if len(chosen) == 7:
            result = [Meal(day=d, meal=slot, recipe_id=o['id'], servings=o['portion'])
                      for d, row in enumerate(chosen, 1) for slot, o in zip(SLOTS, row['choices'])]
            return result if assess(profile, result, catalog)['passed'] else None
        tail = tuple(tuple(o['family'] for o in row['choices']) for row in chosen[-policy['consecutive_slot_limit']:])
        signature = (tuple(sorted(counts.items())), tuple(sorted(families.items())), tuple(sorted(demand.items())), tail)
        if signature in visited:
            return None
        visited.add(signature)
        ranked = []
        for row in by_day[len(chosen)+1]:
            scans += 1
            if scans >= scan_limit:
                return None
            opts = row['choices']
            if any(counts[o['id']] >= (policy['breakfast_repeat_limit'] if i == 0 else policy['main_repeat_limit']) for i,o in enumerate(opts)):
                continue
            if any(families[(i == 0, o['family'])] >= policy['breakfast_repeat_limit' if i == 0 else 'main_repeat_limit'] for i, o in enumerate(opts)):
                continue
            if len(tail) >= policy['consecutive_slot_limit'] and any(all(previous[i] == o['family'] for previous in tail) for i,o in enumerate(opts)):
                continue
            needs = demand.copy()
            for key, amount in row['needs'].items():
                needs[key] = needs.get(key, 0) + amount
            cost = 0.
            for key, amount in needs.items():
                buy = max(0, amount-stock.get(key, 0))
                if prices[key] is None and buy > 0:
                    cost = float('inf'); break
                cost += buy*(prices[key] or 0)
            if cost <= profile.budget + 1e-6:
                ranked.append((sum(counts[o['id']] for o in opts), cost, row['quality'], row, needs))
        ranked.sort(key=lambda item: item[:3])
        for _, _, _, row, needs in ranked:
            result = visit(chosen+[row], counts+Counter(o['id'] for o in row['choices']),
                           families+Counter((i == 0, o['family']) for i, o in enumerate(row['choices'])), needs)
            if result is not None:
                return result
            if nodes >= node_limit or scans >= scan_limit:
                break
        return None
    result = visit([], Counter(), Counter(), {})
    return result, {'strategy': 'diversity_backtracking', 'nodes': nodes, 'scans': scans,
                    'node_limit': node_limit, 'scan_limit': scan_limit, 'found': result is not None,
                    'limit_reached': nodes >= node_limit or scans >= scan_limit}


def repair_week(profile, meals, catalog, candidates):
    """Dislikes are soft: first search without any disliked recipe; only if no verified week exists that way,
    search the full pool, where each disliked food still costs extra so as few as possible are used."""
    dislikes = dislike_matches(profile, catalog)
    if any(dislikes.values()):
        keep = lambda r: not disliked_in(r, profile, catalog, dislikes)
        liked = [r for r in candidates if keep(r)]
        if liked and len(liked) < len(candidates):
            result, event = _repair_expanding(profile, meals, catalog, liked, keep)
            if assess(profile, result, catalog)['passed']:
                event['dislikes'] = 'avoided'
                return result, event
            result, full = _repair_expanding(profile, meals, catalog, candidates)
            full['dislikes'] = 'no verified week without them'
            full['dislike_free_attempt'] = event.get('reason')
            return result, full
    return _repair_expanding(profile, meals, catalog, candidates)


def _repair_expanding(profile, meals, catalog, candidates, keep=lambda r: True):
    result, event = _repair_pool(profile, meals, catalog, candidates)
    if assess(profile, result, catalog)['passed'] or 'meal_quality_policy' not in catalog:
        return result, event
    complete = [r for r in retrieve(profile, catalog) if portion_options(r, catalog) and keep(r)]
    if {r['id'] for r in complete} <= {r['id'] for r in candidates}:
        return result, event
    expanded, final = _repair_pool(profile, meals, catalog, complete)
    final['candidate_expansion'] = {'from': len(candidates), 'to': len(complete),
                                    'first_reason': event['reason'], 'first_recovery': event.get('recovery')}
    return expanded, final


def _repair_pool(profile, meals, catalog, candidates):
    event = {'tool': 'practical_week_search', 'changed_recipes': 0, 'changed_meals': 0,
             'scope': 'Bounded recipe and quarter-portion search; confirmed targets unchanged.',
             'beam_width': 32, 'branches_per_state': 8,
             'ranked_options': 0, 'feasibility_checks': 0}
    policy = catalog.get('meal_quality_policy')
    if not policy or assess(profile, meals, catalog)['passed']:
        event['reason'] = 'No practical policy or draft already passes.'
        return meals, event
    stock = {p.ingredient_id: p.quantity for p in profile.pantry}
    prices = {k: profile.prices.get(k, v.get('price_per_unit')) for k, v in catalog['ingredients'].items()}
    cache, by_day = {}, {}
    event['daily_options'] = {}
    for day in range(1, 8):
        target = profile.for_day(day)
        key = (target.kcal_min, target.kcal_max, target.protein_min)
        if key not in cache:
            cache[key] = _day_options(target, catalog, candidates)
        options, eligible = cache[key]
        by_day[day] = options
        event['daily_options'][str(day)] = {'feasible_day_options': len(options), 'eligible_recipes_by_slot': eligible}
        if day == 1:
            event.update(feasible_day_options=len(options), eligible_recipes_by_slot=eligible)
        if not options:
            event['reason'] = f'No complete day meets the confirmed targets and reviewed meal limits for day {day}.'
            return meals, event
    original = {(m.day, m.meal): m for m in meals}
    def recover(reason):
        result, recovery = _backtrack(profile, catalog, by_day, stock, prices)
        event['beam_failure'] = reason
        event['recovery'] = recovery
        if result is None:
            event['reason'] = reason + ' Bounded recovery did not find a verified week; this is not proof of infeasibility.'
            return meals, event
        event['changed_recipes'] = sum(original.get((m.day,m.meal)) is None or original[(m.day,m.meal)].recipe_id != m.recipe_id for m in result)
        event['changed_meals'] = sum(original.get((m.day,m.meal)) != m for m in result)
        event['reason'] = 'Recovered a fully verified week through bounded diversity backtracking; targets unchanged.'
        return result, event
    # score, cost, recipe counts, breakfast/main family counts, ingredients, days
    beam = [(0., 0., Counter(), Counter(), {}, [])]
    for day in range(1, 8):
        expanded = []
        for score, _, counts, fam_counts, demand, chosen_days in beam:
            ranked = []
            for row in by_day[day]:
                choices = row['choices']
                repeat_penalty = sum(counts[o['id']] * .25 for o in choices)
                draft_changes = sum(original.get((day, slot)) is None or original[(day, slot)].recipe_id != o['id'] for slot, o in zip(SLOTS, choices))
                rank = score + row['quality'] + repeat_penalty + draft_changes * .15
                ranked.append((rank, row))
            ranked.sort(key=lambda item: (item[0], item[1]['gross']))
            event['ranked_options'] += len(ranked)
            taken = 0
            # Filtering after the same stable sort preserves the exact ranking.
            # Stop after eight feasible branches instead of checking every row.
            for rank, row in ranked:
                event['feasibility_checks'] += 1
                choices = row['choices']
                if any(counts[o['id']] >= (policy['breakfast_repeat_limit'] if i == 0 else policy['main_repeat_limit']) for i, o in enumerate(choices)):
                    continue
                if any(fam_counts[(i == 0, o['family'])] >= policy['breakfast_repeat_limit' if i == 0 else 'main_repeat_limit'] for i, o in enumerate(choices)):
                    continue
                if len(chosen_days) >= policy['consecutive_slot_limit'] and any(
                    all(old['choices'][i]['family'] == o['family'] for old in chosen_days[-policy['consecutive_slot_limit']:])
                    for i, o in enumerate(choices)):
                    continue
                new_demand = demand.copy()
                for key, amount in row['needs'].items():
                    new_demand[key] = new_demand.get(key, 0) + amount
                cost = 0.
                for key, amount in new_demand.items():
                    buy = max(0, amount - stock.get(key, 0))
                    if prices[key] is None and buy > 0:
                        cost = float('inf'); break
                    cost += buy * (prices[key] or 0)
                if cost > profile.budget + 1e-6:
                    continue
                new_counts, new_fams = counts.copy(), fam_counts.copy()
                new_counts.update(o['id'] for o in row['choices'])
                new_fams.update((i == 0, o['family']) for i, o in enumerate(row['choices']))
                expanded.append((rank, cost, new_counts, new_fams, new_demand, chosen_days + [row]))
                taken += 1
                if taken >= event['branches_per_state']:
                    break
        if not expanded:
            return recover(f'Beam search exhausted at day {day}.')
        expanded.sort(key=lambda item: (item[0], item[1]))
        # Avoid filling the beam with different permutations of identical weekly stock/count states.
        unique, beam = set(), []
        for state in expanded:
            signature = (tuple(sorted(state[2].items())), tuple(sorted(state[3].items())),
                         tuple(sorted((k, round(v, 6)) for k, v in state[4].items())),
                         tuple(tuple(o['family'] for o in r['choices']) for r in state[5][-policy['consecutive_slot_limit']:]))
            if signature in unique:
                continue
            unique.add(signature); beam.append(state)
            if len(beam) >= event['beam_width']:
                break
    for state in beam:
        result = [Meal(day=d, meal=slot, recipe_id=o['id'], servings=o['portion'])
                  for d, row in enumerate(state[5], 1) for slot, o in zip(SLOTS, row['choices'])]
        if assess(profile, result, catalog)['passed']:
            event['changed_recipes'] = sum(original.get((m.day, m.meal)) is None or original[(m.day, m.meal)].recipe_id != m.recipe_id for m in result)
            event['changed_meals'] = sum(original.get((m.day, m.meal)) != m for m in result)
            event['reason'] = 'Found and fully verified a practical week; user approval still required.'
            return result, event
    return recover('Beam candidates failed final verification.')

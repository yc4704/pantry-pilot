"""Bounded recipe/portion repair. A failed search is not proof of infeasibility.

GLM provides the draft; this tool searches existing, filtered recipes only.
It never changes user targets, nutrition labels, or the source recipe quantities.
"""
from collections import Counter
from itertools import product

from .core import SLOTS, assess, restriction_errors
from .quality import family, meal_energy_ok, portion_options, portion_rule
from .schemas import Meal


def _day_options(profile, catalog, candidates):
    stock = {p.ingredient_id: p.quantity for p in profile.pantry}
    prices = {k: profile.prices.get(k, v.get('price_per_unit')) for k, v in catalog['ingredients'].items()}
    options = {slot: [] for slot in SLOTS}
    allowed = [r for r in candidates if not restriction_errors(r, profile, catalog)]
    for recipe in allowed:
        rule = portion_rule(recipe, catalog)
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
                    'deviation': abs(portion - rule['preferred'])})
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


def repair_week(profile, meals, catalog, candidates):
    event = {'tool': 'practical_week_search', 'changed_recipes': 0, 'changed_meals': 0,
             'scope': 'Bounded recipe and quarter-portion search; confirmed targets unchanged.',
             'beam_width': 32, 'branches_per_state': 8}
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
    # score, cost, recipe counts, main family counts, cumulative ingredients, day choices
    beam = [(0., 0., Counter(), Counter(), {}, [])]
    for day in range(1, 8):
        expanded = []
        for score, _, counts, fam_counts, demand, chosen_days in beam:
            ranked = []
            for row in by_day[day]:
                choices = row['choices']
                if any(counts[o['id']] >= (policy['breakfast_repeat_limit'] if i == 0 else policy['main_repeat_limit']) for i, o in enumerate(choices)):
                    continue
                if any(fam_counts[o['family']] >= policy['main_repeat_limit'] for o in choices[1:]):
                    continue
                if len(chosen_days) >= policy['consecutive_slot_limit'] and any(
                    all(old['choices'][i]['family'] == o['family'] for old in chosen_days[-policy['consecutive_slot_limit']:])
                    for i, o in enumerate(choices)):
                    continue
                repeat_penalty = sum(counts[o['id']] * .25 for o in choices)
                draft_changes = sum(original.get((day, slot)) is None or original[(day, slot)].recipe_id != o['id'] for slot, o in zip(SLOTS, choices))
                rank = score + row['quality'] + repeat_penalty + draft_changes * .15
                ranked.append((rank, row))
            ranked.sort(key=lambda item: (item[0], item[1]['gross']))
            taken = 0
            for rank, row in ranked:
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
                new_fams.update(o['family'] for o in row['choices'][1:])
                expanded.append((rank, cost, new_counts, new_fams, new_demand, chosen_days + [row]))
                taken += 1
                if taken >= event['branches_per_state']:
                    break
        if not expanded:
            event['reason'] = f'Bounded search exhausted at day {day}; it did not find a week satisfying budget, variety and portion rules. Targets were not relaxed.'
            return meals, event
        expanded.sort(key=lambda item: (item[0], item[1]))
        # Avoid filling the beam with different permutations of identical weekly stock/count states.
        unique, beam = set(), []
        for state in expanded:
            signature = (tuple(sorted(state[2].items())), tuple(sorted((k, round(v, 6)) for k, v in state[4].items())),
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
    event['reason'] = 'Final verification failed; original draft preserved.'
    return meals, event

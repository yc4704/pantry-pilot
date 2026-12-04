"""Uses source data but does not import production calculation or validation helpers.

This verifies arithmetic consistency, not the accuracy of source nutrition labels.
"""
from collections import Counter, defaultdict
import math


def _daily_target(profile, day, day_types):
    kind = (day_types or {}).get(str(day), 'training' if day in profile.get('training_days', []) else 'rest')
    return profile.get(kind + '_targets') or profile


def score(profile, meals, catalog, day_types=None):
    lookup = {r['id']: r for r in catalog['recipes']}
    nutrition = defaultdict(lambda: [0.0, 0.0])
    demand = defaultdict(float)
    coverage = Counter((m.get('day'), m.get('meal')) for m in meals)
    expected = {(d, slot) for d in range(1, 8) for slot in ('breakfast', 'lunch', 'dinner')}
    coverage_ok = set(coverage) == expected and all(v == 1 for v in coverage.values())
    valid, restrictions_ok, time_ok, slots_ok = True, True, True, True
    for meal in meals:
        recipe = lookup.get(meal.get('recipe_id'))
        portions = meal.get('servings', 0)
        if recipe is None or not isinstance(portions, (float, int)) or not math.isfinite(portions) or not .25 <= portions <= 4:
            valid = False
            continue
        if recipe.get('quantities_complete') is False:
            valid = False
        nutrition[meal['day']][0] += recipe['nutrition_per_serving']['kcal'] * portions
        nutrition[meal['day']][1] += recipe['nutrition_per_serving']['protein_g'] * portions
        allergen_set = set(recipe.get('allergens', []))
        for ing in recipe['ingredients']:
            key = ing['ingredient_id']
            allergen_set.update(catalog['ingredients'][key].get('allergens', []))
            if key in profile.get('excluded_ingredients', []):
                restrictions_ok = False
            demand[key] += portions / recipe['source_servings'] * ing['quantity']
        if allergen_set & set(profile.get('allergens', [])):
            restrictions_ok = False
        limit = profile.get('max_minutes')
        if limit is not None and (recipe.get('minutes') is None or recipe['minutes'] > limit):
            time_ok = False
        if meal['meal'] not in recipe['meal_types']:
            slots_ok = False
    stock = {i['ingredient_id']: i['quantity'] for i in profile.get('pantry', [])}
    purchase_cost = 0.0
    quantities = {}
    prices_ok = True
    for key, need in demand.items():
        buy = max(need - stock.get(key, 0), 0)
        quantities[key] = round(buy, 4)
        price = profile.get('prices', {}).get(key, catalog['ingredients'][key].get('price_per_unit'))
        if price is None and buy > 0:
            prices_ok = False
        elif price is not None:
            purchase_cost += buy * price
    targets = {d: _daily_target(profile, d, day_types) for d in range(1, 8)}
    calorie_days = sum(targets[d]['kcal_min'] - 1e-6 <= nutrition[d][0] <= targets[d]['kcal_max'] + 1e-6 for d in range(1, 8))
    protein_days = sum(nutrition[d][1] >= targets[d]['protein_min'] - 1e-6 for d in range(1, 8))
    budget_ok = prices_ok and purchase_cost <= profile['budget'] + 1e-6
    return {'coverage_valid': coverage_ok, 'recipe_portions_valid': valid,
            'restriction_compliant': restrictions_ok, 'time_compliant': time_ok, 'slot_compliant': slots_ok,
            'calorie_days_met': calorie_days, 'protein_days_met': protein_days,
            'purchase_cost': round(purchase_cost, 2) if prices_ok else None,
            'budget_met': budget_ok, 'grocery_to_buy': quantities,
            'all_constraints_met': all([coverage_ok, valid, restrictions_ok, time_ok, slots_ok,
                                         calorie_days == 7, protein_days == 7, budget_ok])}


def practical_score(profile, meals, catalog, day_types=None):
    """Independent check of declared product rules; shares policy data, not production helpers."""
    policy = catalog['meal_quality_policy']; rules = policy['recipes']
    lookup = {r['id']: r for r in catalog['recipes']}
    counts, breakfasts, mains, families, breakfast_families = Counter(), Counter(), Counter(), Counter(), Counter()
    same_day = defaultdict(list); slots = {}
    outside, unsuitable, energy_errors = 0, 0, 0
    max_rice, max_eggs = 0., 0.
    for m in meals:
        rid = m['recipe_id']; r = lookup.get(rid); q = m['servings']; rule = rules.get(rid)
        counts[rid] += 1
        fam = (rule or {}).get('family', rid)
        same_day[m['day']].append(fam); slots[m['day'], m['meal']] = fam
        if m['meal'] == 'breakfast':
            breakfasts[rid] += 1
            breakfast_families[fam] += 1
        else: mains[rid] += 1; families[fam] += 1
        if not r or not rule:
            unsuitable += 1; continue
        outside += not rule['min'] - 1e-6 <= q <= rule['max'] + 1e-6
        unsuitable += not rule.get('standalone', True)
        low, high = (.15, .4) if m['meal'] == 'breakfast' else (.25, .5)
        kcal = q * r['nutrition_per_serving']['kcal']
        target = _daily_target(profile, m['day'], day_types)
        energy_errors += not target['kcal_min'] * low - 1e-6 <= kcal <= target['kcal_max'] * high + 1e-6
        for row in r['ingredients']:
            amount = q * row['quantity'] / r['source_servings']
            if row['ingredient_id'] == 'rice_cooked_g': max_rice = max(max_rice, amount)
            if row['ingredient_id'] == 'egg_hardboiled': max_eggs = max(max_eggs, amount)
    repeat_errors = sum(n > max(policy['breakfast_repeat_limit'], policy['main_repeat_limit']) or breakfasts[rid] > policy['breakfast_repeat_limit'] or mains[rid] > policy['main_repeat_limit'] for rid, n in counts.items())
    family_errors = sum(n > policy['main_repeat_limit'] for n in families.values())
    family_errors += sum(n > policy['breakfast_repeat_limit'] for n in breakfast_families.values())
    same_day_errors = sum(len(f) != len(set(f)) for f in same_day.values())
    consecutive_errors = 0; limit = policy['consecutive_slot_limit']
    for s in ('breakfast', 'lunch', 'dinner'):
        for end in range(limit + 1, 8):
            window = [slots.get((d, s)) for d in range(end - limit, end + 1)]
            consecutive_errors += None not in window and len(set(window)) == 1
    coverage = Counter((m['day'], m['meal']) for m in meals)
    complete = set(coverage) == {(d, s) for d in range(1, 8) for s in ('breakfast', 'lunch', 'dinner')} and all(n == 1 for n in coverage.values())
    return {'unique_recipes': len(counts), 'max_recipe_occurrences': max(counts.values(), default=0),
        'portion_violations': outside, 'standalone_violations': unsuitable, 'meal_energy_violations': energy_errors,
        'repeat_violations': repeat_errors, 'family_repeat_violations': family_errors,
        'same_day_repeats': same_day_errors, 'consecutive_repeat_violations': consecutive_errors,
        'max_cooked_rice_g_per_meal': round(max_rice, 2), 'max_hardboiled_eggs_per_meal': round(max_eggs, 2),
        'practical_checks_met': complete and not any((outside, unsuitable, energy_errors, repeat_errors, family_errors, same_day_errors, consecutive_errors))}

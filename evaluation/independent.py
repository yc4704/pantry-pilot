"""Uses source data but does not import production calculation or validation helpers.

This verifies arithmetic consistency, not the accuracy of source nutrition labels.
"""
from collections import Counter, defaultdict
import math


def score(profile, meals, catalog):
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
    calorie_days = sum(profile['kcal_min'] - 1e-6 <= nutrition[d][0] <= profile['kcal_max'] + 1e-6 for d in range(1, 8))
    protein_days = sum(nutrition[d][1] >= profile['protein_min'] - 1e-6 for d in range(1, 8))
    budget_ok = prices_ok and purchase_cost <= profile['budget'] + 1e-6
    return {'coverage_valid': coverage_ok, 'recipe_portions_valid': valid,
            'restriction_compliant': restrictions_ok, 'time_compliant': time_ok, 'slot_compliant': slots_ok,
            'calorie_days_met': calorie_days, 'protein_days_met': protein_days,
            'purchase_cost': round(purchase_cost, 2) if prices_ok else None,
            'budget_met': budget_ok, 'grocery_to_buy': quantities,
            'all_constraints_met': all([coverage_ok, valid, restrictions_ok, time_ok, slots_ok,
                                         calorie_days == 7, protein_days == 7, budget_ok])}

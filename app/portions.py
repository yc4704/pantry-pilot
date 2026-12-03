"""A transparent numerical tool: search serving multipliers, never invent recipes.

Searches a finite quarter-serving grid independently per day; this is a heuristic,
not a globally optimal weekly diet solver. The full weekly verifier is authoritative.
"""
from itertools import product

from .core import SLOTS, assess

GRID = tuple(i / 4 for i in range(1, 17))


def repair_portions(profile, meals, catalog):
    event = {'tool': 'portion_grid_search', 'changed_meals': 0,
             'scope': 'Same recipes; quarter-serving grid 0.25–4. Daily cost heuristic; full week rechecked.'}
    before = assess(profile, meals, catalog)
    structural = {'coverage', 'unknown_recipe', 'allergen', 'excluded_ingredient', 'cooking_time', 'meal_type', 'missing_quantity', 'missing_price'}
    if before['passed'] or any(v['code'] in structural for v in before['violations']):
        event['skipped'] = 'Already passes or has non-portion errors'
        return meals, event
    recipes = {r['id']: r for r in catalog['recipes']}
    stock_share = {p.ingredient_id: p.quantity / 7 for p in profile.pantry}
    repaired = []
    cache = {}
    for day in range(1, 8):
        original = [next(m for m in meals if m.day == day and m.meal == slot) for slot in SLOTS]
        key = tuple((m.recipe_id, m.servings) for m in original)
        if key not in cache:
            selected = [recipes[m.recipe_id] for m in original]
            kcal = [r['nutrition_per_serving']['kcal'] for r in selected]
            protein = [r['nutrition_per_serving']['protein_g'] for r in selected]
            ingredient_vectors = {}
            for position, recipe in enumerate(selected):
                for row in recipe['ingredients']:
                    ingredient_vectors.setdefault(row['ingredient_id'], [0., 0., 0.])[position] += row['quantity'] / recipe['source_servings']
            prices = {i: profile.prices.get(i, catalog['ingredients'][i]['price_per_unit']) for i in ingredient_vectors}
            best, best_score = None, None
            for portions in product(GRID, repeat=3):
                calories = sum(k * p for k, p in zip(kcal, portions))
                if not profile.kcal_min - 1e-6 <= calories <= profile.kcal_max + 1e-6:
                    continue
                if sum(k * p for k, p in zip(protein, portions)) < profile.protein_min - 1e-6:
                    continue
                cost = sum(max(0, sum(v * p for v, p in zip(vector, portions)) - stock_share.get(i, 0)) * (prices[i] or 0)
                           for i, vector in ingredient_vectors.items())
                distance = sum(abs(m.servings - p) for m, p in zip(original, portions))
                candidate_score = (round(cost, 8), distance)
                if best_score is None or candidate_score < best_score:
                    best, best_score = portions, candidate_score
            cache[key] = best
        chosen = cache[key]
        for index, meal in enumerate(original):
            value = chosen[index] if chosen is not None else meal.servings
            repaired.append(meal.model_copy(update={'servings': value}))
    after = assess(profile, repaired, catalog)
    # Never replace a draft with more violations merely to lower a theoretical daily cost.
    if len(after['violations']) > len(before['violations']):
        event['skipped'] = 'Candidate increased the number of unmet checks'
        return meals, event
    old = {(m.day, m.meal): m.servings for m in meals}
    event['changed_meals'] = sum(old[(m.day, m.meal)] != m.servings for m in repaired)
    event['before_violations'] = len(before['violations'])
    event['after_violations'] = len(after['violations'])
    return repaired, event

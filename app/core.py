"""Deterministic arithmetic. No LLM, density guessing or market-price claims."""
import json
import math
import re
from pathlib import Path

from .diet import DIET_LABELS, diet_violations, dislike_matches, taste_score
from .schemas import Meal, Profile

SLOTS = ('breakfast', 'lunch', 'dinner')
NUTRIENTS = ('kcal', 'protein_g', 'carbs_g', 'fat_g')
DATA_DIR = Path(__file__).resolve().parents[1] / 'data'
PRIORITY_BOOST = 5  # "⭐ Prioritize in my meal plans": strong, but never forced past the checks


def load_catalog(directory=DATA_DIR):
    catalog = {key: json.loads((Path(directory) / f'{key}.json').read_text(encoding='utf-8'))
               for key in ('ingredients', 'recipes')}
    quality_rules = {}
    for filename in ('reviewed_supplement.json', 'quick_supplement.json', 'internal_batch2.json', 'fitness_supplement.json',
                     'plant_supplement.json', 'pantry_supplement.json'):
        supplement = Path(directory) / filename
        if not supplement.exists():
            continue
        reviewed = json.loads(supplement.read_text(encoding='utf-8'))
        if set(catalog['ingredients']) & set(reviewed['ingredients']):
            raise ValueError('Review supplement must not silently replace ingredient identities')
        catalog['ingredients'].update(reviewed['ingredients'])
        catalog['recipes'].extend(reviewed['recipes'])
        catalog.setdefault('reviewed_sources', []).extend(reviewed['reviewed_sources'])
        catalog['catalog_revision'] = reviewed['catalog_revision']
        quality_rules.update(reviewed.get('meal_quality_rules', {}))
        for group in reviewed.get('food_identity_groups', []):
            for key in group:
                catalog['ingredients'][key]['food_identity'] = group[0]
    validate_catalog(catalog)
    quality_file = Path(directory) / 'meal_quality.json'
    if quality_file.exists():
        catalog['meal_quality_policy'] = json.loads(quality_file.read_text(encoding='utf-8'))
        if quality_rules.keys() & catalog['meal_quality_policy']['recipes'].keys():
            raise ValueError('Quick-meal rules must not replace existing portion policies')
        catalog['meal_quality_policy']['recipes'].update(quality_rules)
    return catalog


def validate_catalog(catalog):
    ids = set()
    allergen_labels = {'milk', 'egg', 'fish', 'shellfish', 'tree_nut', 'peanut', 'wheat', 'soy', 'sesame'}
    for item in [*catalog['recipes'], *catalog['ingredients'].values()]:
        if not isinstance(item.get('allergens'), list) or not set(item['allergens']) <= allergen_labels:
            raise ValueError('Missing or unsupported allergen metadata; unknown is not allergen-free')
    for recipe in catalog['recipes']:
        if recipe['id'] in ids:
            raise ValueError('Duplicate recipe ID')
        ids.add(recipe['id'])
        if not math.isfinite(recipe['source_servings']) or recipe['source_servings'] <= 0:
            raise ValueError('Recipe must have positive source servings')
        if not recipe['ingredients']:
            raise ValueError('Recipe has no ingredients')
        for row in recipe['ingredients']:
            ingredient = catalog['ingredients'][row['ingredient_id']]
            if row['unit'] != ingredient['unit']:
                raise ValueError(f"Ingredient unit mismatch: {row['ingredient_id']}")
            if not math.isfinite(row['quantity']) or row['quantity'] <= 0:
                raise ValueError('Ingredient amount must be positive')
        for field in NUTRIENTS:
            value = recipe['nutrition_per_serving'][field]
            if not math.isfinite(value) or value < 0:
                raise ValueError('Nutrition must be finite and nonnegative')
    for ingredient in catalog['ingredients'].values():
        price = ingredient.get('price_per_unit')
        if price is not None and (not math.isfinite(price) or price < 0):
            raise ValueError('Invalid price')


def validate_profile(profile, catalog):
    ingredients = catalog['ingredients']
    for ingredient_id in [*profile.prices, *profile.excluded_ingredients]:
        if ingredient_id not in ingredients:
            raise ValueError(f'Unknown ingredient: {ingredient_id}')
    for item in profile.pantry:
        if item.ingredient_id not in ingredients:
            raise ValueError(f'Unknown pantry ingredient: {item.ingredient_id}')
        if item.unit != ingredients[item.ingredient_id]['unit']:
            raise ValueError(f'Pantry unit mismatch: {item.ingredient_id}')


def recipe_allergens(recipe, catalog):
    return set(recipe['allergens']) | {
        a for row in recipe['ingredients']
        for a in catalog['ingredients'][row['ingredient_id']]['allergens']}


def restriction_errors(recipe, profile, catalog):
    errors = []
    if recipe.get('quantities_complete') is False:
        errors.append(('missing_quantity', 'Source contains an unquantified ingredient; excluded from computed plans.'))
    overlap = recipe_allergens(recipe, catalog) & set(profile.allergens)
    if overlap:
        errors.append(('allergen', 'Contains excluded allergen: ' + ', '.join(sorted(overlap))))
    identity = lambda key: catalog['ingredients'][key].get('food_identity', key)
    blocked_foods = {identity(key) for key in profile.excluded_ingredients}
    excluded = {i['ingredient_id'] for i in recipe['ingredients'] if identity(i['ingredient_id']) in blocked_foods}
    if excluded:
        errors.append(('excluded_ingredient', 'Contains excluded ingredient: ' + ', '.join(sorted(excluded))))
    style = getattr(profile, 'diet_style', 'none')
    blocked = diet_violations(recipe, style)
    if blocked:
        errors.append(('diet_style', f'Not {DIET_LABELS[style]}: contains ' + ', '.join(blocked)))
    if profile.max_minutes is not None and (recipe.get('minutes') is None or recipe['minutes'] > profile.max_minutes):
        errors.append(('cooking_time', 'Cooking time exceeds limit or is unknown'))
    return errors


def retrieve(profile, catalog):
    """Small-catalog lexical retrieval; hard filters precede soft preference ranking."""
    validate_profile(profile, catalog)
    tokens = set(re.findall(r'\w+', (profile.preferences + ' ' + profile.cuisine_preference).lower()))
    pantry = {p.ingredient_id for p in profile.pantry if p.quantity > 0}
    dislikes = dislike_matches(profile, catalog)

    def score(recipe):
        text = (recipe['title'] + ' ' + recipe.get('cuisine', '')).lower()
        names = {i['ingredient_id'] for i in recipe['ingredients']}
        return (sum(t in text for t in tokens) * 2 + len(names & pantry) / max(1, len(names))
                + taste_score(recipe, profile, catalog, dislikes)
                + (PRIORITY_BOOST if recipe.get('prioritized') else 0))

    # Archived user dishes stay resolvable for older plans but are never offered again.
    return sorted([r for r in catalog['recipes'] if r.get('meal_types', SLOTS) and not r.get('archived')
                   and not restriction_errors(r, profile, catalog)],
                  key=lambda r: (-score(r), r['id']))


def assess(profile: Profile, meals: list[Meal], catalog, day_types=None):
    validate_profile(profile, catalog)
    recipes = {r['id']: r for r in catalog['recipes']}
    days = [{'day': d, **dict.fromkeys(NUTRIENTS, 0.0)} for d in range(1, 8)]
    required = {}
    errors = []
    slots = [(m.day, m.meal) for m in meals]
    expected = {(d, s) for d in range(1, 8) for s in SLOTS}
    if len(slots) != 21 or set(slots) != expected:
        errors.append({'code': 'coverage', 'message': 'Exactly one breakfast, lunch and dinner per day is required.'})
    for meal in meals:
        recipe = recipes.get(meal.recipe_id)
        if recipe is None:
            errors.append({'code': 'unknown_recipe', 'message': f'Unknown recipe {meal.recipe_id}', 'day': meal.day})
            continue
        for code, message in restriction_errors(recipe, profile, catalog):
            errors.append({'code': code, 'message': message, 'day': meal.day, 'recipe_id': meal.recipe_id})
        if meal.meal not in recipe.get('meal_types', SLOTS):
            errors.append({'code': 'meal_type', 'message': f'{recipe["title"]} is not tagged for {meal.meal}.', 'day': meal.day})
        for key in NUTRIENTS:
            days[meal.day - 1][key] += recipe['nutrition_per_serving'][key] * meal.servings
        for row in recipe['ingredients']:
            key = row['ingredient_id']
            required[key] = required.get(key, 0) + row['quantity'] * meal.servings / recipe['source_servings']
    pantry = {p.ingredient_id: p.quantity for p in profile.pantry}
    groceries = []
    total = 0.0
    priced = True
    for key, amount in sorted(required.items()):
        ingredient = catalog['ingredients'][key]
        used = min(amount, pantry.get(key, 0))
        buy = max(0, amount - used)
        price = profile.prices.get(key, ingredient.get('price_per_unit'))
        cost = buy * price if price is not None else (0.0 if buy == 0 else None)
        if cost is None:
            priced = False
            errors.append({'code': 'missing_price', 'message': f'Enter a price for {ingredient["name"]}.'})
        else:
            total += cost
        groceries.append({'ingredient_id': key, 'name': ingredient['name'], 'unit': ingredient['unit'],
                          'required': round(amount, 4), 'pantry_used': round(used, 4),
                          'to_buy': round(buy, 4), 'unit_price': price,
                          'estimated_cost': round(cost, 4) if cost is not None else None,
                          'price_basis': 'user quote' if key in profile.prices else ingredient.get('price_basis', 'classroom scenario')})
    for day in days:
        target = profile.targets_for(day['day'], day_types)
        day.update(target.model_dump(), day_type=profile.day_type(day['day'], day_types),
                   day_type_source='override' if str(day['day']) in (day_types or {}) else 'profile')
        if day['kcal'] < target.kcal_min - 1e-6 or day['kcal'] > target.kcal_max + 1e-6:
            errors.append({'code': 'calories', 'day': day['day'], 'message': f"Day {day['day']}: {day['kcal']:.0f} kcal outside {target.kcal_min:g}–{target.kcal_max:g}."})
        if day['protein_g'] < target.protein_min - 1e-6:
            errors.append({'code': 'protein', 'day': day['day'], 'message': f"Day {day['day']}: {day['protein_g']:.1f} g protein below {target.protein_min:g} g."})
    if priced and total > profile.budget + 1e-6:
        errors.append({'code': 'budget', 'message': f'Estimated purchase cost ${total:.2f} exceeds ${profile.budget:.2f}.'})
    selected_recipes = [recipes[key] for key in sorted({m.recipe_id for m in meals}) if key in recipes]
    bases = sorted({r.get('nutrition_basis', 'published per-serving recipe label') for r in selected_recipes})
    warnings = ['Nutrition uses source labels or documented USDA ingredient estimates; it is not independently measured.',
                'Costs use classroom scenarios or your quotes, exclude package rounding, taxes and delivery.',
                'Allergen labels cover listed ingredients; brand labels and cross-contact are not assessed.']
    if any(r.get('nutrition_evidence') for r in selected_recipes):
        warnings.append('USDA calculations use the explicit food variant and edible portions. Cooking losses, sauce brands and oil retention introduce uncertainty; sodium is not evaluated.')
    if any(r.get('components') for r in selected_recipes):
        warnings.append('Combined meals are app-authored portions, not original source recipes. Follow each recipe\'s cooked-food prerequisites; assembly times are estimates. Unknown total preparation time fails any time-limit filter.')
    if profile.cuisine_preference:
        available = {r.get('cuisine', 'general').lower() for r in catalog['recipes']}
        if not any(profile.cuisine_preference.lower() in cuisine for cuisine in available):
            warnings.append('This small library does not have verified coverage of your preferred cuisine.')
    from .quality import quality_assessment
    quality = quality_assessment(profile, meals, catalog, day_types)
    if quality is not None:
        errors.extend(quality['violations'])
        warnings.append('Meal-prep defaults limit repetition, source portions and energy distribution. These are product rules, not clinical dietary limits; taste and practicality still need your review.')
    return {'passed': not errors, 'violations': errors, 'warnings': warnings, 'meal_quality': quality,
            'days': [{k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()} for d in days],
            'estimated_purchase_cost': round(total, 2) if priced else None,
            'groceries': groceries,
            'unique_recipes': len({m.recipe_id for m in meals}),
            'nutrition_basis': '; '.join(bases),
            'budget_basis': 'net ingredient amount, scenario/user prices, not checkout total'}

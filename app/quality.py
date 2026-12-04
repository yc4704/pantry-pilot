"""Transparent product defaults for meal practicality, not clinical dietary limits."""
from collections import Counter, defaultdict


def portion_rule(recipe, catalog):
    return catalog.get('meal_quality_policy', {}).get('recipes', {}).get(recipe['id'])


def family(recipe, catalog):
    return (portion_rule(recipe, catalog) or {}).get('family', recipe['id'])


def portion_options(recipe, catalog):
    rule = portion_rule(recipe, catalog)
    if 'meal_quality_policy' not in catalog:
        return tuple(i / 4 for i in range(1, 17))
    if not rule or not rule.get('standalone', True):
        return ()
    return tuple(i / 4 for i in range(1, 17) if rule['min'] <= i / 4 <= rule['max'])


def meal_energy_ok(profile, recipe, servings, slot):
    # Distribution defaults relative to the user's own targets, not new calorie targets.
    low, high = (.15, .40) if slot == 'breakfast' else (.25, .50)
    kcal = recipe['nutrition_per_serving']['kcal'] * servings
    return profile.kcal_min * low - 1e-6 <= kcal <= profile.kcal_max * high + 1e-6


def quality_assessment(profile, meals, catalog, day_types=None):
    policy = catalog.get('meal_quality_policy')
    if not policy:
        return None
    lookup = {r['id']: r for r in catalog['recipes']}
    errors, details = [], []
    counts, main_counts, family_counts, breakfast_families = Counter(), Counter(), Counter(), Counter()
    daily = defaultdict(list)
    slot_days = {}
    def add(code, message, **extra):
        errors.append({'code': code, 'message': message, **extra})
    for meal in meals:
        recipe = lookup.get(meal.recipe_id)
        if not recipe:
            continue
        rule = portion_rule(recipe, catalog)
        label = f"Day {meal.day} {meal.meal}: {recipe['title']}"
        counts[recipe['id']] += 1
        fam = family(recipe, catalog)
        daily[meal.day].append(fam)
        slot_days[(meal.day, meal.meal)] = fam
        if meal.meal != 'breakfast':
            main_counts[recipe['id']] += 1
            family_counts[fam] += 1
        else:
            breakfast_families[fam] += 1
        if not rule:
            add('portion_policy_missing', label + ' has no reviewed meal portion range.', day=meal.day)
        else:
            if not rule.get('standalone', True):
                add('standalone_meal', label + ' is a side/reference, not an eligible standalone meal.', day=meal.day)
            if not rule['min'] - 1e-6 <= meal.servings <= rule['max'] + 1e-6:
                add('portion_range', f"{label}: use {rule['min']:g}–{rule['max']:g} source portions, not {meal.servings:g}.", day=meal.day)
        if not meal_energy_ok(profile.for_day(meal.day, day_types), recipe, meal.servings, meal.meal):
            add('meal_energy', label + ' is too small or too concentrated for this meal under the confirmed daily targets.', day=meal.day, meal=meal.meal)
        details.append({'day': meal.day, 'meal': meal.meal, 'recipe_id': recipe['id'],
            'servings': meal.servings, 'portion_rule': rule,
            'ingredients': [{'ingredient_id': row['ingredient_id'], 'name': catalog['ingredients'][row['ingredient_id']]['name'],
                'quantity': round(row['quantity'] * meal.servings / recipe['source_servings'], 3), 'unit': row['unit']}
                for row in recipe['ingredients']]})
    recipe_limit = max(policy['breakfast_repeat_limit'], policy['main_repeat_limit'])
    grouped_families = {rule['family'] for rule in policy['recipes'].values() if 'family' in rule}
    for rid, total in counts.items():
        breakfast_count = total - main_counts[rid]
        if breakfast_count > policy['breakfast_repeat_limit'] or main_counts[rid] > policy['main_repeat_limit'] or total > recipe_limit:
            add('recipe_repetition', f"{lookup[rid]['title']} appears {total} times; meal-prep limit is {recipe_limit} per week.")
    for fam, count in family_counts.items():
        if count > policy['main_repeat_limit'] and fam in grouped_families:
            add('family_repetition', f'{fam} variants appear {count} times; combined main-meal limit is {policy["main_repeat_limit"]}.')
    for fam, count in breakfast_families.items():
        if count > policy['breakfast_repeat_limit'] and fam in grouped_families:
            add('family_repetition', f'{fam} variants appear {count} times at breakfast; combined breakfast limit is {policy["breakfast_repeat_limit"]}.')
    for day, families in daily.items():
        if len(families) != len(set(families)):
            add('same_day_repeat', f'Day {day}: choose different recipes/meal families within the day.', day=day)
    for slot in ('breakfast', 'lunch', 'dinner'):
        run, previous = 0, None
        for day in range(1, 8):
            current = slot_days.get((day, slot))
            run = run + 1 if current is not None and current == previous else 1
            if current is not None and run > policy['consecutive_slot_limit']:
                add('consecutive_repeat', f'Day {day} {slot}: the same meal family appears more than {policy["consecutive_slot_limit"]} consecutive days.', day=day)
            previous = current
    return {'passed': not errors, 'violations': errors, 'policy_version': policy['version'],
        'unique_recipes': len(counts), 'max_recipe_occurrences': max(counts.values(), default=0),
        'portion_violations': sum(e['code'] == 'portion_range' for e in errors), 'meals': details}

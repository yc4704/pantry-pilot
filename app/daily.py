"""Daily views and consumption snapshots; no LLM.

Logging a meal deducts what it used from the saved settings pantry in the same transaction, and the
log keeps `pantry_used` so that changing the portion or undoing the log restores exactly that amount.
Spices (catalog unit `tsp`) are tracked as have/don't have and are never deducted. Pantry items that
reach 0 are removed; restoring re-adds them.
"""
from datetime import timedelta
import uuid

from . import calendar
from .core import NUTRIENTS, SLOTS, assess
from .schemas import Meal, Profile
from .store import Conflict


def context(value=None, timezone=None, writing=False):
    zone = calendar.zone_name(timezone)
    today = calendar.local_today(zone)
    day = calendar.parse_date(value) if value is not None else today
    if writing and day != today:
        raise Conflict('Meal records can only be changed for today in the selected timezone.')
    return day, zone, day == today


def nutrition(recipe, servings):
    return {key: round(recipe['nutrition_per_serving'][key] * servings, 4) for key in NUTRIENTS}


def pantry_need(record, catalog):
    """Amount of each non-spice ingredient a logged portion uses, in catalog units."""
    recipe = next((r for r in catalog['recipes'] if r['id'] == record['recipe_id']), None)
    if recipe is None:
        return []
    need = {}
    for row in recipe['ingredients']:
        unit = catalog['ingredients'][row['ingredient_id']]['unit']
        if unit == 'tsp':
            continue
        amount = row['quantity'] * record['planned_servings'] / recipe['source_servings'] * record['portion']
        need[row['ingredient_id']] = (need.get(row['ingredient_id'], (0, unit))[0] + amount, unit)
    return [{'ingredient_id': key, 'amount': amount, 'unit': unit} for key, (amount, unit) in need.items()]


def restore_pantry(pantry, used):
    """Give back exactly what a log took, re-adding items that were removed at 0."""
    items = [dict(item) for item in pantry]
    index = {item['ingredient_id']: item for item in items}
    for row in used or []:
        item = index.get(row['ingredient_id'])
        if item is None:
            item = {'ingredient_id': row['ingredient_id'], 'quantity': 0, 'unit': row['unit']}
            items.append(item)
            index[row['ingredient_id']] = item
        item['quantity'] = round(item['quantity'] + row['amount'], 4)
    return items


def deduct_pantry(pantry, need):
    """Take min(have, need) of each ingredient; return the new pantry and what was taken."""
    items = [dict(item) for item in pantry]
    index = {item['ingredient_id']: item for item in items}
    used = []
    for row in need:
        item = index.get(row['ingredient_id'])
        if item is None or item['unit'] != row['unit'] or item['quantity'] <= 0:
            continue
        taken = round(min(item['quantity'], row['amount']), 4)
        if taken <= 0:
            continue
        item['quantity'] = round(item['quantity'] - taken, 4)
        used.append({'ingredient_id': row['ingredient_id'], 'amount': taken, 'unit': row['unit']})
    emptied = {row['ingredient_id'] for row in used if index[row['ingredient_id']]['quantity'] <= 0}
    return [item for item in items if item['ingredient_id'] not in emptied], used


def put_log(store, catalog, payload):
    day, zone, _ = context(payload.date, payload.timezone, writing=True)
    start = calendar.monday(day)
    recipes = {r['id']: r for r in catalog['recipes']}

    def make_record(plan, previous):
        if previous is not None:
            # Changing a consumed proportion still refers to the originally logged meal.
            record = dict(previous)
        else:
            selected = next((m for m in plan['meals'] if m['day'] == day.isoweekday() and m['meal'] == payload.meal), None)
            if selected is None or selected['recipe_id'] not in recipes:
                raise Conflict('The planned meal is unavailable. Review the plan before recording it.')
            recipe = recipes[selected['recipe_id']]
            record = {'id': uuid.uuid4().hex, 'date': payload.date, 'meal': payload.meal,
                      'recipe_id': recipe['id'], 'title': recipe['title'],
                      'planned_servings': selected['servings'], 'plan_version': plan['version'],
                      'planned': nutrition(recipe, selected['servings'])}
        record.update(portion=payload.portion, timezone=zone, logged_at=calendar.utc_now().isoformat())
        record['eaten'] = {key: round(record['planned'][key] * payload.portion, 4) for key in NUTRIENTS}
        return record

    def adjust_pantry(pantry, previous, record):
        restored = restore_pantry(pantry, previous.get('pantry_used') if previous else None)
        return deduct_pantry(restored, pantry_need(record, catalog))

    return store.write_log(payload.date, start.isoformat(), payload.meal, payload.plan_version,
                           make_record, adjust_pantry)


def remaining_groceries(store, catalog, week_start=None, timezone=None):
    """Groceries for the approved plan's unlogged meals from today on, against the current pantry.

    Unlike the plan's frozen assessment, this uses the saved settings pantry and prices, so logging a
    meal or putting shopping on the shelf changes the list. Totals ignore coverage and nutrition checks.
    """
    zone = calendar.zone_name(timezone)
    start = calendar.parse_date(week_start) if week_start else calendar.monday(calendar.local_today(zone))
    if start.weekday() != 0:
        raise ValueError('week_start must be a Monday.')
    snapshot = store.groceries_snapshot(start.isoformat())
    plan, settings = snapshot['plan'], snapshot['settings']
    saved = settings['profile']
    result = {'week_start': start.isoformat(), 'timezone': zone, 'plan_version': None,
              'settings_version': settings['version'], 'budget': saved['budget'],
              'groceries': [], 'estimated_purchase_cost': 0.0, 'meals': []}
    if plan is None:
        return result
    today = calendar.local_today(calendar.zone_name(plan.get('timezone') or zone))
    logged = {(row['date'], row['meal']) for row in snapshot['week_logs']}
    remaining = []
    for meal in plan['meals']:
        day = (start + timedelta(days=meal['day'] - 1)).isoformat()
        if day >= today.isoformat() and (day, meal['meal']) not in logged:
            remaining.append((day, Meal(**meal)))
    profile = Profile(**{**plan['profile'], 'pantry': saved['pantry'], 'prices': saved['prices']})
    checked = assess(profile, [meal for _, meal in remaining], catalog, plan.get('day_types'))
    recipes = {r['id']: r for r in catalog['recipes']}
    uses = {}
    for day, meal in remaining:
        for row in recipes[meal.recipe_id]['ingredients'] if meal.recipe_id in recipes else []:
            uses.setdefault(row['ingredient_id'], []).append({'date': day, 'meal': meal.meal, 'recipe_id': meal.recipe_id})
    result.update(plan_version=plan['version'], estimated_purchase_cost=checked['estimated_purchase_cost'],
                  groceries=[{**row, 'meals': uses.get(row['ingredient_id'], [])} for row in checked['groceries']],
                  meals=[{'date': day, 'meal': meal.meal, 'recipe_id': meal.recipe_id, 'servings': meal.servings}
                         for day, meal in remaining])
    return result


def today_view(store, catalog, date=None, timezone=None):
    day, zone, editable = context(date, timezone)
    start = calendar.monday(day).isoformat()
    snapshot = store.day_snapshot(day.isoformat(), start)
    plan = snapshot['plan']
    result = {'date': day.isoformat(), 'timezone': zone, 'week_start': start, 'day': day.isoweekday(),
              'plan_status': 'none', 'plan_version': None, 'proposal_id': None,
              'day_type': None, 'day_type_source': None, 'targets': None, 'planned': None,
              'eaten': None, 'projected': None, 'meals': [], 'violations': [], 'plan_violations': [], 'checkin': None,
              'editable': False, 'changeable': False, 'extras': [], 'eaten_extras': None}
    extras = [row['extra'] for row in snapshot['logs'] if row.get('extra')]
    result['extras'] = extras
    result['eaten_extras'] = {key: round(sum(x['nutrition'][key] for x in extras), 4) for key in NUTRIENTS}
    if plan is None:
        result['plan_status'] = 'draft' if snapshot['draft_id'] else ('undated' if snapshot['undated'] else 'none')
        result['proposal_id'] = snapshot['draft_id']
        return result
    profile = Profile(**plan['profile'])
    from .checkins import effective_type, projected_assessment
    overrides = dict(plan.get('day_types', {}))
    checkin = snapshot['checkin']
    if checkin:
        overrides[str(day.isoweekday())] = effective_type(profile, day.isoweekday(), checkin)
    targets = profile.targets_for(day.isoweekday(), overrides)
    parsed = [Meal(**m) for m in plan['meals']]
    planned_assessment = assess(profile, parsed, catalog, overrides)
    assessment = projected_assessment(profile, parsed, catalog, day.isoweekday(), overrides, snapshot['logs'], snapshot['week_logs'],
                                     accepted=plan.get('off_target_days'))
    recipes = {r['id']: r for r in catalog['recipes']}
    logs = {row['meal']: row for row in snapshot['logs']}
    meals = []
    for slot in SLOTS:
        meal = next((m for m in plan['meals'] if m['day'] == day.isoweekday() and m['meal'] == slot), None)
        if meal is None:
            continue
        recipe = recipes.get(meal['recipe_id'])
        recorded = logs.get(slot)
        meals.append({**meal, 'title': recipe['title'] if recipe else meal['recipe_id'],
                      'planned': nutrition(recipe, meal['servings']) if recipe else None,
                      'log': recorded, 'eaten': recorded['eaten'] if recorded else None})
    result.update(plan_status='approved', plan_version=plan['version'], editable=editable,
                  changeable=day >= calendar.local_today(zone),
                  day_type=profile.day_type(day.isoweekday(), overrides),
                  day_type_source='checkin' if checkin else ('approved_override' if str(day.isoweekday()) in overrides else 'profile'),
                  checkin=checkin, projected=assessment['projected'],
                  targets={**targets.model_dump(), 'kcal_display': (targets.kcal_min + targets.kcal_max) / 2},
                  planned={key: planned_assessment['days'][day.weekday()][key] for key in NUTRIENTS},
                  eaten={key: round(sum(row['eaten'][key] for row in logs.values()), 4) for key in NUTRIENTS},
                  meals=meals,
                  violations=[v for v in assessment['violations'] if v.get('day') == day.isoweekday()],
                  off_target=(plan.get('off_target_days') or {}).get(str(day.isoweekday())) if day.isoweekday() in assessment['off_target_days'] else None,
                  plan_violations=[v for v in assessment['violations'] if 'day' not in v])
    return result

"""Catalog-only single meal proposals, shared preservation rules and explicit approval."""
from . import calendar
from .schemas import Meal, Profile
from .core import retrieve
from .quality import portion_options, meal_energy_ok
from .checkins import projected_assessment, past_days
from .store import Conflict


def protect_slots(current, candidate, logs):
    # Always use the approved plan's timezone, not a caller-supplied override.
    locked = {(m['day'], m['meal']) for m in current['meals'] if m['day'] in past_days(current)}
    locked.update((calendar.parse_date(r['date']).isoweekday(), r['meal']) for r in logs)
    old = {(m['day'], m['meal']): m for m in current['meals']}
    new = {(m['day'], m['meal']): m for m in candidate['meals']}
    if any(old.get(key) != new.get(key) for key in locked):
        raise Conflict('Already logged or past meals are locked. Change only remaining meals.')
    if candidate.get('timezone') != current.get('timezone'):
        raise Conflict('Keep the approved plan timezone when editing this week.')
    allowed_day = calendar.parse_date(candidate['adjustment_date']).isoweekday() if candidate.get('kind') == 'day_adjust' else None
    for day, value in current.get('day_types', {}).items():
        if int(day) != allowed_day and candidate.get('day_types', {}).get(day) != value:
            raise Conflict('Preserve approved training/rest day overrides when editing the week.')


def meal_changes(original, candidate):
    return [{'day': old.day, 'meal': old.meal, 'recipe_id': old.recipe_id,
             'new_recipe_id': new.recipe_id, 'before': old.servings, 'after': new.servings}
            for old, new in zip(original, candidate) if old != new]


def _context(store, catalog, payload):
    """Validate a single-meal change request against the approved plan; shared by both endpoints."""
    date = calendar.parse_date(payload.date)
    week = calendar.monday(date).isoformat()
    if payload.week_start is not None and payload.week_start != week:
        raise ValueError('date must belong to week_start.')
    snapshot = store.replacement_snapshot(week, payload.plan_version)
    plan, logs = snapshot['plan'], snapshot['logs']
    zone = calendar.zone_name(plan.get('timezone'))
    if payload.timezone is not None and calendar.zone_name(payload.timezone) != zone:
        raise Conflict('Use the approved plan timezone.')
    if date < calendar.local_today(zone):
        raise Conflict('Past meals cannot be replaced.')
    if any(r['date'] == payload.date and r['meal'] == payload.meal for r in logs):
        raise Conflict('This meal is already logged and cannot be replaced.')
    original = [Meal(**m) for m in plan['meals']]
    old = next((m for m in original if m.day == date.isoweekday() and m.meal == payload.meal), None)
    if old is None:
        raise Conflict('The selected meal is missing from this plan.')
    profile = Profile(**plan['profile'])
    current_logs = [r for r in logs if r['date'] == payload.date]

    def verify(meals):
        return projected_assessment(profile, meals, catalog, old.day, plan.get('day_types'), current_logs, logs, past_days(plan))
    return {'week': week, 'zone': zone, 'snapshot': snapshot, 'plan': plan, 'logs': logs, 'original': original,
            'old': old, 'profile': profile, 'verify': verify}


def _search(ctx, catalog, recipe_id=None):
    """Best passing (score, meals, assessment) per candidate recipe, best first, and the attempt count."""
    old, original, profile = ctx['old'], ctx['original'], ctx['profile']
    target = profile.for_day(old.day, ctx['plan'].get('day_types'))
    candidates = [r for r in retrieve(profile, catalog) if old.meal in r['meal_types'] and r['id'] != old.recipe_id
                  and (recipe_id is None or r['id'] == recipe_id)][:24]
    best = {}
    attempts = 0
    for priority, recipe in enumerate(candidates):
        for servings in portion_options(recipe, catalog):
            if 'meal_quality_policy' in catalog and not meal_energy_ok(target, recipe, servings, old.meal):
                continue
            attempts += 1
            candidate = [Meal(day=m.day, meal=m.meal, recipe_id=recipe['id'], servings=servings) if m is old else m for m in original]
            assessment = ctx['verify'](candidate)
            score = (abs(servings - old.servings), priority, assessment['estimated_purchase_cost'])
            if assessment['passed'] and (recipe['id'] not in best or score < best[recipe['id']]['score']):
                best[recipe['id']] = {'score': score, 'recipe': recipe, 'servings': servings,
                                      'meals': candidate, 'assessment': assessment}
    return sorted(best.values(), key=lambda row: row['score']), attempts


def _meal_nutrition(recipe, servings):
    values = recipe['nutrition_per_serving']
    return {'kcal': round(values['kcal'] * servings, 1), 'protein_g': round(values['protein_g'] * servings, 1)}


def replacement_options(store, catalog, payload, limit=3):
    """Up to `limit` verified swaps for one meal. Persists nothing; picking one goes through replace-meal."""
    ctx = _context(store, catalog, payload)
    recipes = {r['id']: r for r in catalog['recipes']}
    old = ctx['old']
    current = recipes.get(old.recipe_id)
    ranked, _ = _search(ctx, catalog)
    return {
        'current': {'recipe_id': old.recipe_id, 'title': current['title'] if current else old.recipe_id,
                    'servings': old.servings, **(_meal_nutrition(current, old.servings) if current else {'kcal': None, 'protein_g': None})},
        'options': [{'recipe_id': row['recipe']['id'], 'title': row['recipe']['title'], 'servings': row['servings'],
                     **_meal_nutrition(row['recipe'], row['servings']), 'minutes': row['recipe'].get('minutes'),
                     'day_kcal': round(row['assessment']['projected']['kcal'], 1),
                     'day_protein_g': round(row['assessment']['projected']['protein_g'], 1),
                     'estimated_purchase_cost': row['assessment']['estimated_purchase_cost']}
                    for row in ranked[:limit]]}


def replacement(store, catalog, payload, persist=True):
    ctx = _context(store, catalog, payload)
    if payload.recipe_id and payload.recipe_id not in {r['id'] for r in catalog['recipes']}:
        raise ValueError('Unknown recipe. Choose a verified catalog recipe.')
    original, plan, logs, zone, snapshot = ctx['original'], ctx['plan'], ctx['logs'], ctx['zone'], ctx['snapshot']
    before = ctx['verify'](original)
    ranked, attempts = _search(ctx, catalog, payload.recipe_id)
    found = bool(ranked)
    best, checked = (ranked[0]['meals'], ranked[0]['assessment']) if found else (original, before)
    profile = ctx['profile']
    proposal = {'kind': 'meal_replace', 'mode': 'deterministic', 'model': None, 'trace': [],
                'profile': profile.model_dump(), 'meals': [m.model_dump() for m in best],
                'week_start': ctx['week'], 'timezone': zone, 'day_types': plan.get('day_types', {}),
                'adjustment_date': payload.date, 'adjustment_timezone': zone,
                'source_plan_version': plan['version'], 'week_logs_snapshot': logs,
                'before_assessment': before, 'assessment': checked,
                'status': 'ready_for_review' if found else 'needs_changes',
                'changes': meal_changes(original, best), 'replacement_found': found,
                'search': {'combinations': attempts, 'candidate_limit': 24,
                           'reason': 'Verified catalog replacement; review before saving.' if found else
                           'No passing replacement found within the catalog search. Original plan is unchanged.'}}
    if not persist:
        return {**proposal, 'activity_revision': snapshot['revision'], 'base_version': snapshot['base']}
    return store.create_replacement(proposal, snapshot)

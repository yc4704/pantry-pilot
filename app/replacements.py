"""Catalog-only single meal proposals, shared preservation rules and explicit approval."""
from . import calendar
from .schemas import Meal, Profile
from .core import restriction_errors, retrieve
from .quality import family, portion_options, meal_energy_ok
from .checkins import projected_assessment, past_days, ACCEPTABLE, day_signature
from .diet import dislike_matches, disliked_in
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

    def verify(meals, accepted=None):
        # One meal on old.day changes: other logged days' totals (today, when old.day is later) are carried, not re-judged.
        return projected_assessment(profile, meals, catalog, old.day, plan.get('day_types'), current_logs, logs, past_days(plan),
                                    plan.get('off_target_days') if accepted is None else accepted, carry_other_days=True)
    return {'week': week, 'zone': zone, 'snapshot': snapshot, 'plan': plan, 'logs': logs, 'original': original,
            'old': old, 'profile': profile, 'verify': verify, 'current_logs': current_logs, 'date': payload.date}


def _meal_nutrition(recipe, servings):
    values = recipe['nutrition_per_serving']
    return {'kcal': round(values['kcal'] * servings, 1), 'protein_g': round(values['protein_g'] * servings, 1)}


def _window(ctx, catalog):
    """The day target minus what is eaten (logged today) and the other planned, unlogged meals of the day."""
    old, profile, plan = ctx['old'], ctx['profile'], ctx['plan']
    target = profile.for_day(old.day, plan.get('day_types'))
    recipes = {r['id']: r for r in catalog['recipes']}
    logged = {r['meal']: r for r in ctx['current_logs']}
    eaten = {k: round(sum(r['eaten'][k] for r in logged.values()), 1) for k in ('kcal', 'protein_g')}
    other = {'kcal': 0.0, 'protein_g': 0.0}
    for m in ctx['original']:
        if m.day == old.day and m.meal != old.meal and m.meal not in logged and m.recipe_id in recipes:
            for k, v in _meal_nutrition(recipes[m.recipe_id], m.servings).items():
                other[k] += v
    fixed = {k: eaten[k] + other[k] for k in eaten}
    return target, {'kcal_min': round(target.kcal_min - fixed['kcal'], 1), 'kcal_max': round(target.kcal_max - fixed['kcal'], 1),
                    'protein_min': round(max(0.0, target.protein_min - fixed['protein_g']), 1)}, eaten, \
        {k: round(v, 1) for k, v in other.items()}


def best_portion(recipe, catalog, target, window, slot):
    """The one serving size used both in the list and when saving: fit the day first, then the meal-share
    default, then the middle of the window. With no fitting size, the closest miss."""
    middle = (window['kcal_min'] + window['kcal_max']) / 2
    values = recipe['nutrition_per_serving']
    def key(p):
        kcal, protein = values['kcal'] * p, values['protein_g'] * p
        fits = window['kcal_min'] - 1e-6 <= kcal <= window['kcal_max'] + 1e-6 and protein >= window['protein_min'] - 1e-6
        share = 'meal_quality_policy' not in catalog or meal_energy_ok(target, recipe, p, slot)
        miss = max(0, window['kcal_min'] - kcal, kcal - window['kcal_max']) + 4 * max(0, window['protein_min'] - protein)
        return (not (fits and share), not fits, round(miss, 6), round(abs(kcal - middle), 6), -protein, p)
    options = portion_options(recipe, catalog)
    return min(options, key=key) if options else None


def _coverage(recipe, servings, catalog, pantry, prices):
    """This meal's ingredients against the current shelf; spices (tsp) count as have/don't have."""
    have = total = 0
    cost, priced = 0.0, True
    for row in recipe['ingredients']:
        ing = catalog['ingredients'][row['ingredient_id']]
        if ing['unit'] == 'tsp':
            continue
        total += 1
        gap = row['quantity'] * servings / recipe['source_servings'] - pantry.get(row['ingredient_id'], 0)
        if gap <= 1e-6:
            have += 1
            continue
        price = prices.get(row['ingredient_id'], ing.get('price_per_unit'))
        if price is None:
            priced = False
        else:
            cost += gap * price
    return {'have': have, 'total': total}, round(cost, 2) if priced else None


def _matches(recipe, query, catalog):
    q = query.strip().lower()
    names = [recipe['title']] + [catalog['ingredients'][r['ingredient_id']]['name'] for r in recipe['ingredients']] + recipe.get('off_list', [])
    return any(q in n.lower() for n in names)


GROUPS = ('mine', 'other', 'off')


def option_fit(target, assessment, meal_kcal, slot, catalog):
    """How the day lands after one meal change: fits, or over/under (kcal, protein, or this meal's share)."""
    day_kcal, day_protein = round(assessment['projected']['kcal'], 1), round(assessment['projected']['protein_g'], 1)
    over = max(0.0, day_kcal - target.kcal_max)
    under = max(0.0, target.kcal_min - day_kcal)
    short = max(0.0, target.protein_min - day_protein)
    low, high = (.15, .40) if slot == 'breakfast' else (.25, .50)
    share = None
    if 'meal_quality_policy' in catalog:
        share = 'low' if meal_kcal < target.kcal_min * low - 1e-6 else 'high' if meal_kcal > target.kcal_max * high + 1e-6 else None
    status = 'over' if over > 1e-6 else 'under' if under > 1e-6 or short > 1e-6 else \
        ('over' if share == 'high' else 'under' if share == 'low' else 'fits')
    return {'day_kcal': day_kcal, 'day_protein_g': day_protein, 'status': status,
            'over_kcal': round(over) if over > 1e-6 else None, 'under_kcal': round(under) if under > 1e-6 else None,
            'protein_short': round(short) if short > 1e-6 else None, 'meal_share': share}


def ranked_options(ctx, catalog, settings=None, query=None, filter=None, recipe_id=None):
    """Every eligible dish for one meal, each at its best serving size, grouped and ranked (stage 5d).

    Allergens, diet style, excluded foods, the time limit and the current dish never appear. A dish is
    listed only if its sole failing checks are calories, protein or meal share on this day; repetition,
    budget and data failures leave it out.
    """
    old, profile = ctx['old'], ctx['profile']
    target, window, eaten, other = _window(ctx, catalog)
    pantry = {p['ingredient_id']: p['quantity'] for p in (settings or {}).get('pantry', [])}
    prices = (settings or {}).get('prices') or {}
    dislikes = dislike_matches(profile, catalog)
    out = []
    rejected = []
    rejected_codes = set()
    for recipe in retrieve(profile, catalog):
        if old.meal not in recipe['meal_types'] or recipe['id'] == old.recipe_id or (recipe_id and recipe['id'] != recipe_id):
            continue
        servings = best_portion(recipe, catalog, target, window, old.meal)
        if servings is None:
            continue
        meals = [Meal(day=m.day, meal=m.meal, recipe_id=recipe['id'], servings=servings) if m is old else m for m in ctx['original']]
        assessment = ctx['verify'](meals)
        blocked = [v for v in assessment['violations'] if not (v.get('day') == old.day and v['code'] in ACCEPTABLE)]
        if blocked:
            if recipe_id:
                rejected = [v['message'] for v in blocked]
                rejected_codes = {v['code'] for v in blocked}
            continue
        meal = _meal_nutrition(recipe, servings)
        fit = option_fit(target, assessment, meal['kcal'], old.meal, catalog)
        status = fit['status']
        coverage, cost = _coverage(recipe, servings, catalog, pantry, prices)
        disliked = disliked_in(recipe, profile, catalog, dislikes)
        source = recipe.get('source', 'catalog')
        group = 'off' if status != 'fits' or disliked else 'mine' if source == 'user' else 'other'
        out.append({'recipe_id': recipe['id'], 'title': recipe['title'], 'source': 'user' if source == 'user' else 'catalog',
                    'servings': servings, **meal, **fit, 'disliked': disliked,
                    'minutes': recipe.get('minutes'), 'pantry_coverage': coverage, 'estimated_purchase_cost': cost,
                    'has_estimate': bool(recipe.get('has_estimate')), 'prioritized': bool(recipe.get('prioritized')),
                    'group': group, 'recommended': False, '_meals': meals, '_assessment': assessment, '_recipe': recipe})
    middle = (target.kcal_min + target.kcal_max) / 2
    def rank(o):
        cov = o['pantry_coverage']
        return (abs(o['day_kcal'] - middle), -(o['day_protein_g'] - target.protein_min),
                -(cov['have'] / cov['total'] if cov['total'] else 1), o['estimated_purchase_cost'] if o['estimated_purchase_cost'] is not None else 1e9,
                o['recipe_id'])
    out.sort(key=lambda o: (GROUPS.index(o['group']), rank(o)))
    if query:
        out = [o for o in out if _matches(o['_recipe'], query, catalog)]
    if filter == 'mine':
        out = [o for o in out if o['source'] == 'user']
    elif filter == 'quick':
        out = [o for o in out if o['minutes'] is not None and o['minutes'] <= 20]
    elif filter == 'on_shelf':
        out = [o for o in out if o['pantry_coverage']['total'] and o['pantry_coverage']['have'] / o['pantry_coverage']['total'] >= .75]
    if out and out[0]['group'] == 'mine':
        out[0]['recommended'] = True
    return out, {'target': target, 'window': window, 'eaten': eaten, 'other': other,
                 'rejected': rejected, 'rejected_codes': rejected_codes}


def _public(option):
    return {k: v for k, v in option.items() if not k.startswith('_')}


def _explain_missing_option(ctx, catalog, settings, recipe, recipes):
    if recipe is None:
        return None
    rid, title = recipe['id'], recipe['title']
    targeted, info = ranked_options(ctx, catalog, settings, recipe_id=rid)
    if targeted:
        return None  # The option is eligible but excluded by this search or filter.
    conflicts = []
    if 'same_day_repeat' in info['rejected_codes']:
        requested_family = family(recipe, catalog)
        logged = {row['meal'] for row in ctx['current_logs']}
        for m in ctx['original']:
            other = recipes.get(m.recipe_id)
            if m is not ctx['old'] and m.day == ctx['old'].day and other and family(other, catalog) == requested_family:
                conflicts.append({'meal': m.meal, 'title': other['title'], 'changeable': m.meal not in logged})
    restrictions = [msg for _, msg in restriction_errors(recipe, ctx['profile'], catalog)]
    reasons = restrictions or info['rejected']
    if conflicts:
        reasons = [f"{c['meal'].capitalize()} already has {c['title']}. Choose a different dish for that meal first."
                   if c['changeable'] else f"{c['meal'].capitalize()} already has {c['title']} and is logged."
                   for c in conflicts]
    if rid == ctx['old'].recipe_id:
        reasons = ['This dish is already planned for this meal.']
    return {'recipe_id': rid, 'title': title, 'conflicts': conflicts,
            'reason': ' '.join(reasons) or 'This dish is unavailable for the selected meal.'}


def replacement_options(store, catalog, payload, limit=None):
    """All eligible swaps for one meal, ranked and grouped. Persists nothing; picking one goes through replace-meal."""
    ctx = _context(store, catalog, payload)
    recipes = {r['id']: r for r in catalog['recipes']}
    old = ctx['old']
    current = recipes.get(old.recipe_id)
    settings = store.settings()['profile']
    options, info = ranked_options(ctx, catalog, settings, payload.query, payload.filter)
    requested_id = payload.requested_recipe_id
    blocked_request = None
    if requested_id and not any(o['recipe_id'] == requested_id for o in options):
        blocked_request = _explain_missing_option(ctx, catalog, settings, recipes.get(requested_id), recipes)
    if limit is not None:
        options = options[:limit]
    target = info['target']
    return {
        'date': payload.date, 'meal': old.meal,
        'current': {'recipe_id': old.recipe_id, 'title': current['title'] if current else old.recipe_id,
                    'servings': old.servings, **(_meal_nutrition(current, old.servings) if current else {'kcal': None, 'protein_g': None})},
        'day_target': {'kcal_min': target.kcal_min, 'kcal_max': target.kcal_max, 'protein_min': target.protein_min},
        'window': info['window'], 'eaten': info['eaten'], 'other_meals': info['other'],
        'groups': {g: [_public(o) for o in options if o['group'] == g] for g in GROUPS},
        'options': [_public(o) for o in options], 'blocked_request': blocked_request}


def off_target_reason(option, meal):
    if option['over_kcal']:
        return f"{option['over_kcal']} kcal over"
    if option['under_kcal']:
        return f"{option['under_kcal']} kcal under"
    if option['protein_short']:
        return f"protein short {option['protein_short']} g"
    return f"{'large' if option['meal_share'] == 'high' else 'small'} for a {meal}"


def replacement(store, catalog, payload, persist=True):
    ctx = _context(store, catalog, payload)
    requested = next((r for r in catalog['recipes'] if r['id'] == payload.recipe_id), None)
    if payload.recipe_id and requested is None:
        raise ValueError('Unknown recipe. Choose a verified catalog recipe.')
    original, plan, logs, zone, snapshot = ctx['original'], ctx['plan'], ctx['logs'], ctx['zone'], ctx['snapshot']
    before = ctx['verify'](original)
    options, info = ranked_options(ctx, catalog, store.settings()['profile'], recipe_id=payload.recipe_id)
    accept = bool(getattr(payload, 'accept_off_target', False))
    if payload.recipe_id:
        chosen = options[0] if options else None
        if chosen and chosen['status'] != 'fits' and not accept:
            chosen = None  # off target only when the user picked "Save anyway"
    else:
        # Chat or a plain "swap": never an off-target dish on its own.
        chosen = next((o for o in options if o['status'] == 'fits'), None)
    off_target_days = dict(plan.get('off_target_days', {}))
    found = chosen is not None
    if found:
        best = chosen['_meals']
        if chosen['status'] != 'fits':
            off_target_days[str(ctx['old'].day)] = {'date': payload.date, 'meal': payload.meal, 'reason': off_target_reason(chosen, payload.meal),
                                                     'meals': day_signature(best, ctx['old'].day)}
        checked = ctx['verify'](best, off_target_days)
    else:
        best, checked = original, before
    profile = ctx['profile']
    reason = ('Off target by your choice; review before saving.' if found and chosen['status'] != 'fits' else
              'Verified replacement; review before saving.' if found else
              'No passing replacement found. Original plan is unchanged.')
    if requested and not found:
        if options:
            mismatch = off_target_reason(options[0], payload.meal)
            reason = f'This dish is outside the target ({mismatch}). Choose "Save anyway" to keep it.'
        else:
            rejected = [message for _, message in restriction_errors(requested, profile, catalog)] or info['rejected']
            if rejected:
                reason = ' '.join(rejected)
    proposal = {'kind': 'meal_replace', 'mode': 'deterministic', 'model': None, 'trace': [],
                'profile': profile.model_dump(), 'meals': [m.model_dump() for m in best],
                'week_start': ctx['week'], 'timezone': zone, 'day_types': plan.get('day_types', {}),
                'adjustment_date': payload.date, 'adjustment_timezone': zone,
                'source_plan_version': plan['version'], 'week_logs_snapshot': logs,
                'before_assessment': before, 'assessment': checked, 'off_target_days': off_target_days,
                'user_accepted': bool(found and chosen['status'] != 'fits'),
                'status': 'ready_for_review' if found and checked['passed'] else 'needs_changes',
                'changes': meal_changes(original, best), 'replacement_found': found,
                'search': {'candidates': len(options), 'reason': reason}}
    if not persist:
        return {**proposal, 'activity_revision': snapshot['revision'], 'base_version': snapshot['base']}
    return store.create_replacement(proposal, snapshot)

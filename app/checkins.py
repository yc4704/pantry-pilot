"""User-confirmed day targets and bounded portion adjustments; no model calls."""
from itertools import product
import uuid

from . import calendar
from .core import assess, retrieve, NUTRIENTS
from .daily import context, nutrition
from .quality import portion_options, meal_energy_ok
from .schemas import Profile, Meal


def effective_type(profile, day, record):
    if record['result'] == 'as_planned':
        return profile.day_type(day)
    return 'rest' if record['result'] == 'rest' else 'training'


def projected_assessment(profile, meals, catalog, day, day_types, logs, week_logs=None, past_days=(), accepted=None,
                         carry_other_days=False):
    """`carry_other_days`: for a change confined to `day` (one meal swapped), calorie/protein deviations on
    other days that already have logs (in practice, today) can't be caused or fixed by it. They are reported
    as `carried_deviations` instead of blocking, so an off-target today doesn't lock the rest of the week."""
    result = assess(profile, meals, catalog, day_types)
    recorded_days = {}
    for row in week_logs if week_logs is not None else logs:
        recorded_days.setdefault(calendar.parse_date(row['date']).isoweekday(), {})[row['meal']] = row
    recorded_days[day] = {r['meal']: r for r in logs}
    lookup = {r['id']: r for r in catalog['recipes']}
    def keep(error):
        if error.get('day') not in recorded_days:
            return True
        if error['code'] in ('calories', 'protein'):
            return False
        return not (error['code'] == 'meal_energy' and error.get('meal') in recorded_days[error['day']])
    errors = [v for v in result['violations'] if keep(v)]
    for checked_day, recorded in recorded_days.items():
        totals = dict.fromkeys(NUTRIENTS, 0.)
        for meal in (m for m in meals if m.day == checked_day):
            if meal.meal in recorded:
                values = recorded[meal.meal]['eaten']
            elif meal.recipe_id in lookup:
                values = nutrition(lookup[meal.recipe_id], meal.servings)
            else:
                continue  # assess retains unknown_recipe; never invent a replacement.
            for key in NUTRIENTS:
                totals[key] += values[key]
        # Off-plan food (stage 6) logged that day counts as eaten.
        for row in recorded.values():
            if row.get('extra'):
                for key in NUTRIENTS:
                    totals[key] += row['eaten'][key]
        totals = {k: round(v, 4) for k, v in totals.items()}
        target = profile.targets_for(checked_day, day_types)
        if not target.kcal_min - 1e-6 <= totals['kcal'] <= target.kcal_max + 1e-6:
            errors.append({'code': 'calories', 'day': checked_day, 'message': f"Day {checked_day}: eaten plus remaining meals {totals['kcal']:g} kcal outside {target.kcal_min:g}–{target.kcal_max:g}."})
        if totals['protein_g'] < target.protein_min - 1e-6:
            errors.append({'code': 'protein', 'day': checked_day, 'message': f"Day {checked_day}: eaten plus remaining protein {totals['protein_g']:g} g below {target.protein_min:g} g."})
        result['days'][checked_day - 1].update(totals)
    historical = [v for v in errors if v.get('day') in past_days and v['code'] in ('calories', 'protein')]
    errors = [v for v in errors if v not in historical]
    carried = [v for v in errors if carry_other_days and v['code'] in ('calories', 'protein')
               and v.get('day') != day and v.get('day') in recorded_days]
    errors = [v for v in errors if v not in carried]
    result.update(passed=not errors, violations=errors, historical_deviations=historical, carried_deviations=carried, consumption_basis='Logged snapshots plus remaining planned meals',
                  projected={k: result['days'][day - 1][k] for k in NUTRIENTS})
    if result['meal_quality']:
        quality = result['meal_quality']
        quality['violations'] = [v for v in quality['violations'] if keep(v)]
        quality['passed'] = not quality['violations']
    return apply_accepted(result, meals, accepted)


# "Save anyway" (stage 5d): the user may keep a day over or under target. Only these checks, only on that
# day, and only while that day's meals are exactly what the user accepted; any change re-checks the day.
ACCEPTABLE = ('calories', 'protein', 'meal_energy')


def day_signature(meals, day):
    rows = [m.model_dump() if hasattr(m, 'model_dump') else m for m in meals]
    return sorted([r['meal'], r['recipe_id'], r['servings']] for r in rows if r['day'] == day)


def accepted_days(meals, accepted):
    return {int(d) for d, record in (accepted or {}).items() if record.get('meals') == day_signature(meals, int(d))}


def apply_accepted(result, meals, accepted):
    days = accepted_days(meals, accepted)
    moved = [v for v in result['violations'] if v.get('day') in days and v['code'] in ACCEPTABLE]
    if moved:
        result['violations'] = [v for v in result['violations'] if v not in moved]
        result['passed'] = not result['violations']
        if result.get('meal_quality'):
            quality = result['meal_quality']
            quality['violations'] = [v for v in quality['violations'] if not (v.get('day') in days and v['code'] in ACCEPTABLE)]
            quality['passed'] = not quality['violations']
    result['accepted_deviations'] = moved
    result['off_target_days'] = sorted(days)
    return result


def adjustment(plan, logs, catalog, record, day, zone, week_logs, allow_replacement=True, search_budget=None, trigger=None):
    """Re-fit today's unlogged meals. `record` is a check-in (day type may change); `trigger={'date'}` is off-plan
    food (stage 6): the day type stays and the proposal kind is `extra_adjust`."""
    search_budget = [12000] if search_budget is None else search_budget
    profile = Profile(**plan['profile'])
    original = [Meal(**m) for m in plan['meals']]
    logged_slots = {r['meal'] for r in logs}
    editable = [m for m in original if m.day == day and m.meal not in logged_slots]
    if not editable:
        return None
    overrides = dict(plan.get('day_types', {})) if trigger else {**plan.get('day_types', {}), str(day): effective_type(profile, day, record)}
    target = profile.for_day(day, overrides)
    recipes = {r['id']: r for r in catalog['recipes']}
    eaten = {k: round(sum(r['eaten'][k] for r in logs), 4) for k in NUTRIENTS}
    domains = []
    for meal in editable:
        recipe = recipes.get(meal.recipe_id)
        domains.append(tuple(p for p in portion_options(recipe, catalog)
                             if 'meal_quality_policy' not in catalog or meal_energy_ok(target, recipe, p, meal.meal)) if recipe else ())
    before = projected_assessment(profile, original, catalog, day, overrides, logs, week_logs, past_days(plan), plan.get('off_target_days'))
    best, checked, score = original, before, None
    searched = 0
    for portions in product(*domains):
        if search_budget[0] <= 0:
            break
        search_budget[0] -= 1
        searched += 1
        projected = {k: eaten[k] + sum(recipes[m.recipe_id]['nutrition_per_serving'][k] * p for m, p in zip(editable, portions)) for k in NUTRIENTS}
        if not target.kcal_min - 1e-6 <= projected['kcal'] <= target.kcal_max + 1e-6 or projected['protein_g'] < target.protein_min - 1e-6:
            continue
        replacements = {m.meal: p for m, p in zip(editable, portions)}
        candidate = [m.model_copy(update={'servings': replacements[m.meal]}) if m.day == day and m.meal in replacements else m for m in original]
        verification = projected_assessment(profile, candidate, catalog, day, overrides, logs, week_logs, past_days(plan), plan.get('off_target_days'))
        if not verification['passed']:
            continue
        rank = (sum(m.servings != p for m, p in zip(editable, portions)),
                sum(abs(m.servings - p) for m, p in zip(editable, portions)),
                abs(projected['kcal'] - (target.kcal_min + target.kcal_max) / 2), verification['estimated_purchase_cost'])
        if score is None or rank < score:
            best, checked, score = candidate, verification, rank
    passed = checked['passed']
    if not passed and allow_replacement:
        from .replacements import meal_changes
        # Search the remaining meals together: a rest-to-training increase may
        # require both mains to change. Logged meals and other days stay fixed.
        available = retrieve(profile, catalog)
        desired = ((target.kcal_min + target.kcal_max) / 2 - eaten['kcal']) / len(editable)
        choices = []
        for meal in editable:
            options = [(r, p) for r in available if meal.meal in r['meal_types']
                       for p in portion_options(r, catalog)
                       if 'meal_quality_policy' not in catalog or meal_energy_ok(target, r, p, meal.meal)]
            options.sort(key=lambda option: (option[0]['id'] != meal.recipe_id,
                         abs(option[0]['nutrition_per_serving']['kcal'] * option[1] - desired),
                         option[0]['id'], option[1]))
            choices.append(options)
        for combination in product(*choices):
            if search_budget[0] <= 0:
                break
            search_budget[0] -= 1
            projected = {k: eaten[k] + sum(r['nutrition_per_serving'][k] * p for r, p in combination) for k in NUTRIENTS}
            if not target.kcal_min - 1e-6 <= projected['kcal'] <= target.kcal_max + 1e-6 or projected['protein_g'] < target.protein_min - 1e-6:
                continue
            replacements = {m.meal: (r['id'], p) for m, (r, p) in zip(editable, combination)}
            candidate = [m.model_copy(update={'recipe_id': replacements[m.meal][0], 'servings': replacements[m.meal][1]})
                         if m.day == day and m.meal in replacements else m for m in original]
            verification = projected_assessment(profile, candidate, catalog, day, overrides, logs, week_logs, past_days(plan), plan.get('off_target_days'))
            if verification['passed']:
                best, checked, passed = candidate, verification, True
                break
        if passed:
            changes = meal_changes(original, best)
        else:
            changes = []
    else:
        changes = [{'meal': old.meal, 'recipe_id': old.recipe_id, 'before': old.servings, 'after': new.servings}
                   for old, new in zip(original, best) if old != new]
    replaced = any(old.recipe_id != new.recipe_id for old, new in zip(original, best))
    return {'kind': 'extra_adjust' if trigger else 'day_adjust', 'trigger': 'extra' if trigger else 'checkin',
            'mode': 'deterministic', 'model': None, 'trace': [],
            'profile': profile.model_dump(), 'meals': [m.model_dump() for m in best],
            'week_start': plan['week_start'], 'timezone': plan.get('timezone', zone),
            'day_types': overrides, 'adjustment_date': trigger['date'] if trigger else record['date'], 'adjustment_timezone': zone,
            'source_plan_version': plan['version'], 'checkin_id': None if trigger else record['id'], 'logs_snapshot': logs, 'week_logs_snapshot': week_logs,
            'eaten': eaten, 'projected': checked['projected'], 'assessment': checked, 'off_target_days': plan.get('off_target_days', {}),
            'before_assessment': before, 'status': 'ready_for_review' if passed else 'needs_changes',
            'changes': changes,
            'search': {'combinations': 12000-search_budget[0] if allow_replacement else searched,
                       'limit': 12000, 'strategy': 'catalog_replacement' if replaced else ('portions' if passed else 'bounded_catalog_search'),
                       'joint_remaining_meals': replaced,
                       'reason': 'Verified remaining meals and portions; review before saving.' if passed else
                       'No passing adjustment found within bounded catalog and portion search. Targets and saved menu remain unchanged.'}}


def post_checkin(store, catalog, payload):
    date, zone, _ = context(payload.date, payload.timezone, writing=True)
    day = date.isoweekday()
    def build(plan, logs, week_logs):
        profile = Profile(**plan['profile'])
        record = {**payload.model_dump(exclude={'plan_version'}), 'timezone': zone,
                  'id': uuid.uuid4().hex, 'logged_at': calendar.utc_now().isoformat()}
        new_type = effective_type(profile, day, record)
        if new_type == 'rest' and payload.intensity is not None:
            raise ValueError('Training intensity must be null on a rest day.')
        current_type = profile.day_type(day, plan.get('day_types'))
        proposal = adjustment(plan, logs, catalog, record, day, zone, week_logs) if new_type != current_type else None
        reason = 'unchanged_day_type' if new_type == current_type else ('all_meals_logged' if proposal is None else 'review_adjustment')
        return record, proposal, {'day': day, 'planned_day_type': profile.day_type(day),
                                  'approved_day_type': current_type, 'new_day_type': new_type, 'reason': reason}
    return store.write_checkin(payload.date, calendar.monday(date).isoformat(), payload.plan_version, build)


def assess_saved(payload, catalog, week_logs=None):
    profile = Profile(**payload['profile'])
    meals = [Meal(**m) for m in payload['meals']]
    if payload.get('kind') in ('day_adjust', 'meal_replace', 'extra_adjust', 'custom_meal') or week_logs:
        day = calendar.parse_date(payload['adjustment_date']).isoweekday() if payload.get('adjustment_date') else 1
        observed = week_logs if week_logs is not None else payload.get('week_logs_snapshot', payload.get('logs_snapshot', []))
        logs = [r for r in observed if calendar.parse_date(r['date']).isoweekday() == day]
        return projected_assessment(profile, meals, catalog, day, payload.get('day_types'), logs, observed, past_days(payload),
                                    payload.get('off_target_days'),
                                    carry_other_days=payload.get('kind') in ('meal_replace', 'custom_meal'))
    return apply_accepted(assess(profile, meals, catalog, payload.get('day_types')), meals, payload.get('off_target_days'))


def past_days(plan):
    from datetime import timedelta
    if not plan.get('week_start'):
        return ()
    start = calendar.parse_date(plan['week_start'])
    today = calendar.local_today(calendar.zone_name(plan.get('timezone')))
    return tuple(d for d in range(1, 8) if start + timedelta(days=d - 1) < today)

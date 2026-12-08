"""Off-plan food (v1 stage 6): preview, log, undo, and the remaining-meal adjustment it may trigger.

Sources, in order: one of your dishes (user_recipe) > labelled "Other food" in your kitchen (label) >
catalog or USDA data (database) > an Avo estimate with a range (estimate). Checks use the middle of a range.
Logged items join the day's logs (see Store._extra_rows), so every projection counts them.
"""
import re
import uuid

from . import calendar
from .core import NUTRIENTS
from .dishes import canonical_unit, parse_text, preview as preview_dish
from .schemas import DishLineIn, DishPreviewInput, Meal, Profile

EXTRA_SOURCES = ('database', 'label', 'estimate', 'user_recipe')
FILLER = {'a', 'an', 'the', 'some', 'of', 'my', 'piece', 'pieces', 'bit', 'little', 'small', 'large', 'big', 'and', 'with'}


def _core(text):
    words = re.findall(r'[a-z]+|[一-鿿]+', (text or '').lower())
    return {w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w for w in words} - FILLER


def _same(a, b):
    ca, cb = _core(a), _core(b)
    return bool(ca) and (ca == cb or ca <= cb or cb <= ca)


def _scale(values, factor):
    return {k: round(values[k] * factor, 1) for k in NUTRIENTS}


# Amounts people type or say in chat that parse_text (built for recipe lines) doesn't read.
MEASURE = r'(\d+(?:\.\d+)?)\s*(ml|millilit(?:er|re)s?|l|lit(?:er|re)s?|g|grams?|kg|oz|fl\.? ?oz|lbs?|毫升|升|克|千克|公斤)(?![a-z])'
MEASURE_UNITS = {'毫升': 'ml', '升': 'l', '克': 'g', '千克': 'kg', '公斤': 'kg'}
WORD_NUMBERS = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'half': .5, 'half a': .5}
SIZES = r'(?:small|medium|large|regular|tall|grande|venti|小杯|中杯|大杯|超大杯)'
CONTAINERS = r'(?:cups?|glass(?:es)?|bottles?|cans?|bowls?|pieces?|slices?|bars?|servings?|portions?)'
BAG_AMOUNT = re.compile(rf'^(\d+(?:\.\d+)?|half a|half|an?|one|two|three|four)\s+'
                        rf'(?:({SIZES})\s+)?bags?\b\s+(?:(?:of|bags?\s+of)\s+)?(.+)$', re.I)
ZH_NUMBERS = {'一': 1, '两': 2, '二': 2, '三': 3, '四': 4, '五': 5, '半': .5}
ZH_MEASURE = r'([一两二三四五半])\s*(杯|碗|个|块|片|包|瓶|罐|根|份|盒|袋|勺|支)'


def _tidy(text):
    text = re.sub(r'\b(?:about|around|roughly|approximately|approx\.?|maybe)\s*(?=[,，。.]|$)', '', text, flags=re.I)
    text = re.sub(r'(?:大约|大概|约)\s*(?=[,，。]|$)', '', text)
    return re.sub(r'\s+', ' ', re.sub(r'^[\s,，。.;:]+|[\s,，。.;:]+$', '', re.sub(r'\s*[,，]\s*(?=[,，])', '', text))).strip()


def parse_extra_amount(text):
    """(quantity, unit, name) for off-plan food. Reads what recipe-line parsing doesn't: a measure anywhere
    ("…, about 500 ml"), word counts ("one medium cup", "a medium"), a size alone ("medium boba tea" = 1),
    and Chinese counts ("一杯", "中杯"). Size words stay in the name: they change the estimate."""
    text = re.sub(r'\s+', ' ', str(text)).strip()
    if bag := BAG_AMOUNT.match(text):
        count, size, name = bag.groups()
        quantity = WORD_NUMBERS.get(count.lower())
        return float(count) if quantity is None else float(quantity), 'count', _tidy(' '.join(filter(None, (size, name))))
    quantity, unit, name = parse_text(text)
    if quantity is not None:
        size = re.match(rf'^\S+\s+({SIZES})\s', text, re.I)  # "1 medium boba tea": recipe parsing drops the size
        return quantity, unit or 'count', f'{size.group(1)} {name}' if size and not name.lower().startswith(size.group(1).lower()) else name
    measure = re.search(MEASURE, text, re.I)
    if measure:
        unit = canonical_unit(MEASURE_UNITS.get(measure.group(2), measure.group(2).lower().replace('.', '')))
        rest = re.sub(r'(?:about|around|roughly|approximately|大约|大概|约)\s*$', '', text[:measure.start()].rstrip(), flags=re.I) + text[measure.end():]
        name = _strip_count(_tidy(rest))[2] or _tidy(rest)
        return float(measure.group(1)), unit, name
    q, u, n = _strip_count(text)
    if q is not None:
        return q, u, n
    zh = re.search(ZH_MEASURE, text)
    if zh:
        return ZH_NUMBERS[zh.group(1)], 'count', _tidy(text[:zh.start()] + ' ' + text[zh.end():])
    if re.search(rf'(?<![a-z]){SIZES}(?![a-z])', text, re.I):
        return 1.0, 'count', _tidy(text)
    return None, None, text


def _strip_count(text):
    """'One medium cup, boba tea' -> (1, 'count', 'medium boba tea'); 'a medium boba tea' -> (1, 'count', 'medium boba tea')."""
    match = re.match(rf'^(half an?|half|an?|one|two|three|four)\s+(?:({SIZES})\s+)?(?:{CONTAINERS}\b)?\s*(?:of\b)?[\s,，]*(.*)$', text, re.I)
    if not match or not (match.group(3) or match.group(2)):
        return None, None, None
    number = WORD_NUMBERS.get(re.sub(r' an?$', ' a', match.group(1).lower()), 1)
    name = _tidy(' '.join(x for x in (match.group(2), match.group(3)) if x))
    return float(number), 'count', name


def _amount(payload):
    """(name, amount, unit) from free text or fields. amount None means "ask how much"."""
    if payload.text and not payload.name:
        quantity, unit, name = parse_extra_amount(payload.text.strip())
        return name.strip() or payload.text.strip(), quantity, unit or 'count'
    return (payload.name or '').strip(), payload.amount, payload.unit or 'count'


def _kitchen_match(name, others):
    return next((o for o in others if _same(name, o['name'])), None)


def preview_extra(payload, catalog, settings, user_dishes, lookup, model):
    """No writes. A draft to log, or `needs` (at most 2 questions)."""
    name, amount, unit = _amount(payload)
    if not name:
        return {'needs': [{'field': 'name', 'question': 'What did you eat?'}], 'name': '', 'amount': None, 'unit': unit}
    others = settings['profile'].get('pantry_other', [])
    other = _kitchen_match(name, others)
    kitchen = None
    if other:
        same_unit = other['unit'] == unit
        kitchen = {'id': other['id'], 'name': other['name'], 'quantity': other['quantity'], 'unit': other['unit'],
                   'take_amount': min(other['quantity'], amount) if same_unit and amount else min(other['quantity'], 1)}
    draft = {'name': name, 'amount': amount, 'unit': unit, 'nutrition': None, 'kcal_low': None, 'kcal_high': None,
             'source': None, 'source_ref': None, 'pantry_other': kitchen, 'needs': [], 'reason': None}
    if typed := payload.kcal:
        # The user typed the numbers (a label, a menu): that's the record.
        values = {'kcal': typed, 'protein_g': payload.protein_g or 0, 'carbs_g': payload.carbs_g or 0, 'fat_g': payload.fat_g or 0}
        return {**draft, 'amount': amount or 1, 'nutrition': {k: round(v, 1) for k, v in values.items()},
                'kcal_low': round(typed, 1), 'kcal_high': round(typed, 1), 'source': 'label', 'source_ref': 'You entered the numbers'}
    if amount is None:
        draft['needs'].append({'field': 'amount', 'question': f'About how much {name} did you have?'})
        return draft
    dish = next((d for d in user_dishes if not d.get('archived') and _same(name, d['name'])), None)
    if dish and unit in ('count', 'serving', 'servings', 'portion', 'plate', 'bowl'):
        values = _scale(dish['nutrition_per_serving'], amount)
        low, high = dish.get('kcal_range_per_serving') or (values['kcal'] / amount, values['kcal'] / amount)
        return {**draft, 'unit': 'serving', 'nutrition': values, 'kcal_low': round(low * amount, 1), 'kcal_high': round(high * amount, 1),
                'source': 'user_recipe', 'source_ref': f"Your dish: {dish['name']}"}
    if other and other.get('nutrition_per_unit') and other['unit'] == unit:
        values = _scale(other['nutrition_per_unit'], amount)
        return {**draft, 'nutrition': values, 'kcal_low': values['kcal'], 'kcal_high': values['kcal'],
                'source': 'label', 'source_ref': f"Your kitchen: {other['name']}" + (f" · {other['label_note']}" if other.get('label_note') else '')}
    line = DishLineIn(name=name, quantity=amount, unit=unit)
    result = preview_dish(DishPreviewInput(servings=1, lines=[line]), catalog, Profile(**settings['profile']), lookup, model)
    resolved = result['lines'][0]
    if not resolved.get('nutrition'):
        draft['needs'].append({'field': 'kcal', 'question': f"Avo couldn't find {name}. Do you know roughly how many calories it had?"})
        draft['reason'] = resolved.get('reason')
        return draft
    values = {k: round(resolved['nutrition'][k], 1) for k in NUTRIENTS}
    estimate = resolved['source'] == 'estimate'
    return {**draft, 'nutrition': values,
            'kcal_low': round(resolved['kcal_low'], 1) if estimate and resolved.get('kcal_low') is not None else values['kcal'],
            'kcal_high': round(resolved['kcal_high'], 1) if estimate and resolved.get('kcal_high') is not None else values['kcal'],
            'source': 'estimate' if estimate else 'database', 'source_ref': resolved.get('ref'),
            'grams': resolved.get('grams')}


def build_extra(payload, zone):
    nutrition = payload.nutrition.model_dump()
    low = payload.kcal_low if payload.kcal_low is not None else nutrition['kcal']
    high = payload.kcal_high if payload.kcal_high is not None else nutrition['kcal']
    if payload.source != 'estimate':
        low = high = nutrition['kcal']
    if not low - 0.5 <= nutrition['kcal'] <= high + 0.5:
        raise ValueError('The calorie range must include the logged calories.')
    return {'id': uuid.uuid4().hex[:12], 'date': payload.date, 'timezone': zone, 'name': payload.name.strip(),
            'amount': payload.amount, 'unit': payload.unit, 'nutrition': {k: round(v, 1) for k, v in nutrition.items()},
            'kcal_low': round(low, 1), 'kcal_high': round(high, 1), 'source': payload.source,
            'source_ref': payload.source_ref, 'pantry_other_id': payload.take_other_id,
            'logged_at': calendar.utc_now().isoformat()}


NO_ADJUST = ("Your remaining meals can't be adjusted without going below your minimum — your menu stays as is.")


def after_extra(store, catalog, date, zone, wants_adjust=True):
    """What the day looks like after logging: kcal left, and an extra_adjust proposal when it's out of range.

    Uses the real total (a day kept off target by choice is not waived here). Only unlogged meals may change,
    and only to a day that is back in range without going below the minimums; otherwise no proposal.
    """
    from .checkins import adjustment, past_days, projected_assessment
    day = calendar.parse_date(date)
    week = calendar.monday(day).isoformat()
    snapshot = store.day_snapshot(date, week)
    plan, logs = snapshot['plan'], snapshot['logs']
    eaten = {k: round(sum(r['eaten'][k] for r in logs), 1) for k in NUTRIENTS}
    result = {'eaten': eaten, 'left_kcal': None, 'adjustment': None, 'note': None, 'next_meal': None, 'out_of_range': False}
    if plan is None:
        return result
    profile = Profile(**plan['profile'])
    weekday = day.isoweekday()
    target = profile.targets_for(weekday, plan.get('day_types'))
    meals = [Meal(**m) for m in plan['meals']]
    raw = projected_assessment(profile, meals, catalog, weekday, plan.get('day_types'), logs, snapshot['week_logs'], past_days(plan))
    projected = raw['projected']
    result['left_kcal'] = max(0, round(target.kcal_max - eaten['kcal']))
    logged = {r['meal'] for r in logs}
    remaining = [m for m in meals if m.day == weekday and m.meal not in logged]
    result['next_meal'] = next((s for s in ('breakfast', 'lunch', 'dinner') if any(m.meal == s for m in remaining)), None)
    out = any(v.get('day') == weekday and v['code'] in ('calories', 'protein') for v in raw['violations'])
    result['out_of_range'] = out
    result['projected'] = projected
    if not out or not remaining or not wants_adjust:
        return result
    replacement = store.replacement_snapshot(week, plan['version'])
    accepted = {d: r for d, r in (plan.get('off_target_days') or {}).items() if int(d) != weekday}
    proposal = adjustment({**plan, 'off_target_days': accepted}, logs, catalog, None, weekday, zone, replacement['logs'],
                          trigger={'date': date})
    if proposal is None or proposal['status'] != 'ready_for_review':
        result['note'] = NO_ADJUST
        return result
    result['adjustment'] = store.create_replacement(proposal, replacement)
    return result

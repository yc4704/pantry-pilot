"""Automatic daily targets from body inputs. Pure functions: code computes, the model never does.

Formula (v1 handoff 1b): Mifflin-St Jeor BMR, activity factors per day type, a goal adjustment with
health guardrails, a +/-150 kcal range rounded to 10 kcal, and protein from grams per kilogram.
"""
import math

from .schemas import DayTargets

SEX_TERM = {'male': 5, 'female': -161, None: -78}  # None = skipped: midpoint of the two terms
DEFAULT_AGE = 30
TRAINING_FACTOR = {'light': 1.45, 'moderate': 1.6, 'hard': 1.75}
REST_FACTOR = 1.3
LOSS_PCT = {'gentle': 0.10, 'standard': 0.15}
GAIN_PCT, GAIN_CAP = 0.10, 350
DEFICIT_CAP = 500
HALF_RANGE = 150
PROTEIN_PER_KG = {'lose_fat': 2.0, 'build_muscle': 1.8, 'maintain': 1.6, 'tone_up': 2.0}
PROTEIN_LIMITS = (60, 220)
KCAL_LIMITS = (500, 6000)  # DayTargets bounds for kcal_max
KCAL_MIN_CAP = 5000        # DayTargets bound for kcal_min (always above any BMR the input limits allow)
CAP_NOTE = 'Your estimate is above what this app plans for, so it was capped. Please check targets with a doctor or dietitian.'
NOTE = 'A starting estimate, not medical advice.'
CHECK_NOTE = 'Please check calorie goals with a doctor or dietitian.'


class TargetInputError(ValueError):
    pass


def _round(value, step):
    return int(round(value / step) * step)


def bmr(weight_kg, height_cm, age, sex):
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + SEX_TERM[sex]


def _day(base, factor, profile, deficit_allowed):
    tdee = base * factor
    adjustment = 0.0
    capped = False
    if profile.goal == 'lose_fat' and deficit_allowed:
        adjustment = -tdee * LOSS_PCT[profile.pace]
        if -adjustment > DEFICIT_CAP:
            adjustment, capped = -DEFICIT_CAP, True
    elif profile.goal == 'build_muscle':
        adjustment = min(tdee * GAIN_PCT, GAIN_CAP)
        capped = tdee * GAIN_PCT > GAIN_CAP
    midpoint = tdee + adjustment
    # Never below basal needs: the bottom of the range (midpoint - 150) stays at or above BMR.
    floor = base + HALF_RANGE
    floored = midpoint < floor
    midpoint = max(midpoint, floor)
    if floored:  # round up, so rounding to 10 can't pull the bottom of the range under BMR
        midpoint = math.ceil(midpoint / 10) * 10
    low = max(_round(midpoint - HALF_RANGE, 10), KCAL_LIMITS[0])
    high = min(_round(midpoint + HALF_RANGE, 10), KCAL_LIMITS[1])
    limit_capped = low > KCAL_MIN_CAP
    low = min(low, KCAL_MIN_CAP, high)
    return (low, high), {'factor': factor, 'tdee': round(tdee), 'adjustment_kcal': round(adjustment),
                         'adjustment_capped': capped, 'bmr_floor_applied': floored, 'midpoint': round(midpoint),
                         'limit_capped': limit_capped}


def compute_targets(profile):
    """Return training/rest DayTargets plus an explanation. Needs height and weight."""
    if profile.height_cm is None or profile.weight_kg is None:
        raise TargetInputError('Height and weight are needed to estimate targets.')
    estimated = []
    age = profile.age
    if age is None:
        age, _ = DEFAULT_AGE, estimated.append('age')
    if profile.sex is None:
        estimated.append('sex')
    base = bmr(profile.weight_kg, profile.height_cm, age, profile.sex)
    no_deficit = []
    if profile.health_flags:
        no_deficit.append('health_flags')
    if profile.age is not None and profile.age < 18:
        no_deficit.append('under_18')
    deficit_allowed = not no_deficit
    training, training_info = _day(base, TRAINING_FACTOR[profile.training_intensity], profile, deficit_allowed)
    rest, rest_info = _day(base, REST_FACTOR, profile, deficit_allowed)
    per_kg = PROTEIN_PER_KG[profile.goal]
    protein = min(max(_round(per_kg * profile.weight_kg, 5), PROTEIN_LIMITS[0]), PROTEIN_LIMITS[1])
    notes = [NOTE]
    if estimated:
        notes.append('An average was used for: ' + ', '.join(estimated) + '.')
    if no_deficit and profile.goal == 'lose_fat':
        notes.append('No calorie deficit was applied. ' + (CHECK_NOTE if 'health_flags' in no_deficit else
                     'Fat-loss pacing is not offered under 18.'))
    elif 'health_flags' in no_deficit:
        notes.append(CHECK_NOTE)
    if training_info['limit_capped'] or rest_info['limit_capped']:
        notes.append(CAP_NOTE)
    return {
        'training_targets': DayTargets(kcal_min=training[0], kcal_max=training[1], protein_min=protein).model_dump(),
        'rest_targets': DayTargets(kcal_min=rest[0], kcal_max=rest[1], protein_min=protein).model_dump(),
        'explanation': {
            'bmr': round(base), 'formula': 'Mifflin-St Jeor', 'age_used': age, 'sex_term': SEX_TERM[profile.sex],
            'estimated_inputs': estimated, 'goal': profile.goal,
            'pace': profile.pace if profile.goal == 'lose_fat' else None,
            'deficit_applied': profile.goal == 'lose_fat' and deficit_allowed, 'no_deficit_reasons': no_deficit,
            'training_day': training_info, 'rest_day': rest_info,
            'protein_g_per_kg': per_kg, 'protein_g': protein, 'notes': notes}}


def suggested(profile):
    try:
        return compute_targets(profile)
    except TargetInputError:
        return None


def apply_auto(profile):
    """Auto mode: replace client target numbers with computed ones. Legacy single targets mirror rest days."""
    result = compute_targets(profile)
    data = {**profile.model_dump(), 'training_targets': result['training_targets'],
            'rest_targets': result['rest_targets'], **result['rest_targets']}
    return type(profile).model_validate(data), result

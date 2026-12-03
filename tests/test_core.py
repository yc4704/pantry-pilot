import copy

import pytest
from pydantic import ValidationError

from app.core import assess, retrieve, validate_catalog
from app.schemas import Profile, Meal


def test_yield_scaling_and_inventory_deducted_once(catalog, profile, meals):
    result = assess(Profile(**profile), [Meal(**m) for m in meals], catalog)
    assert result['passed']
    assert result['days'][0]['kcal'] == 1500
    assert result['days'][0]['protein_g'] == 60
    assert result['estimated_purchase_cost'] == pytest.approx(7.2)
    groceries = {g['ingredient_id']: g for g in result['groceries']}
    assert groceries['rice']['required'] == 2100
    assert groceries['rice']['to_buy'] == 1600
    assert groceries['egg']['to_buy'] == 16
    assert profile['pantry'][0]['quantity'] == 500


def test_pantry_surplus_not_negative_cost(catalog, profile, meals):
    profile['pantry'][0]['quantity'] = 10000
    assert assess(Profile(**profile), list(map(lambda x: Meal(**x), meals)), catalog)['estimated_purchase_cost'] == 4


def test_duplicate_slots_and_unknown_recipe_are_not_silently_accepted(catalog, profile, meals):
    meals[0]['recipe_id'] = 'invented'
    meals[-1] = meals[-2]
    result = assess(Profile(**profile), [Meal(**m) for m in meals], catalog)
    assert not result['passed']
    assert {'unknown_recipe', 'coverage'} <= {e['code'] for e in result['violations']}


def test_allergen_and_time_filters_and_checks(catalog, profile, meals):
    profile.update(allergens=['egg'], max_minutes=10)
    p = Profile(**profile)
    assert retrieve(p, catalog) == []
    codes = {e['code'] for e in assess(p, [Meal(**m) for m in meals], catalog)['violations']}
    assert {'allergen', 'cooking_time'} <= codes


def test_unknown_price_fails_closed(catalog, profile, meals):
    catalog['ingredients']['rice']['price_per_unit'] = None
    result = assess(Profile(**profile), [Meal(**m) for m in meals], catalog)
    assert not result['passed']
    assert result['estimated_purchase_cost'] is None
    assert 'missing_price' in {v['code'] for v in result['violations']}


def test_pantry_wrong_unit_rejected(catalog, profile, meals):
    profile['pantry'][0]['unit'] = 'cup'
    with pytest.raises(ValueError, match='unit'):
        assess(Profile(**profile), [Meal(**m) for m in meals], catalog)


def test_recipe_unit_mismatch_rejected(catalog):
    catalog['recipes'][0]['ingredients'][0]['unit'] = 'cup'
    with pytest.raises(ValueError, match='unit'):
        validate_catalog(catalog)


def test_unknown_allergen_metadata_does_not_mean_allergen_free(catalog):
    del catalog['ingredients']['egg']['allergens']
    with pytest.raises(ValueError, match='allergen'):
        validate_catalog(catalog)


def test_incomplete_quantities_are_excluded(catalog, profile, meals):
    catalog['recipes'][0]['quantities_complete'] = False
    assert retrieve(Profile(**profile), catalog) == []
    result = assess(Profile(**profile), [Meal(**m) for m in meals], catalog)
    assert not result['passed']
    assert 'missing_quantity' in {e['code'] for e in result['violations']}


@pytest.mark.parametrize('change', [{'budget': -1}, {'budget': float('nan')},
    {'kcal_min': 2000, 'kcal_max': 1000}, {'allergens': ['mystery']},
    {'pantry': [{'ingredient_id': 'rice', 'unit': 'g', 'quantity': -1}]}])
def test_invalid_profile_rejected(profile, change):
    with pytest.raises(ValidationError):
        Profile(**(profile | change))


def test_price_override_applies_without_mutating_catalog(catalog, profile, meals):
    before = copy.deepcopy(catalog)
    profile['prices'] = {'rice': 0.01}
    result = assess(Profile(**profile), [Meal(**m) for m in meals], catalog)
    assert result['estimated_purchase_cost'] == 20
    assert not result['passed']
    assert catalog == before

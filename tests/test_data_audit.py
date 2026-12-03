from copy import deepcopy
from app.schemas import Profile
from research.data_foundation.audit_current import coverage, find_repeated_day_witness


def test_coverage_filters_missing_quantities_and_allergens(catalog):
    c = deepcopy(catalog)
    c['recipes'][0]['quantities_complete'] = False
    result = coverage(Profile(), c)
    assert result['slot_counts'] == {'breakfast': 0, 'lunch': 0, 'dinner': 0}
    assert result['daily_kcal_upper_bound'] == 0
    c['recipes'][0]['quantities_complete'] = True
    result = coverage(Profile(allergens=['egg']), c)
    assert result['slot_counts'] == {'breakfast': 0, 'lunch': 0, 'dinner': 0}


def test_witness_proves_feasible_plan_but_not_product_quality(catalog):
    p = Profile(budget=100, kcal_min=1500, kcal_max=1500, protein_min=60)
    result = find_repeated_day_witness(p, catalog)
    assert result['status'] == 'witness_found'
    assert result['assessment']['passed']
    assert len(result['meals']) == 21
    assert result['scope'] == 'same three meals repeated seven days; no variety or complete-meal claim'


def test_search_miss_is_not_claim_of_global_infeasibility(catalog):
    result = find_repeated_day_witness(Profile(budget=0), catalog)
    assert result['status'] == 'no_witness_in_restricted_search'
    assert result['globally_infeasible'] is None

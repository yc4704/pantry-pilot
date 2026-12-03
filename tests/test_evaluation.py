import pytest
from evaluation.independent import score
from evaluation.run import summarize


def test_independent_scorer_hand_calculated(catalog, profile, meals):
    result = score(profile, meals, catalog)
    assert result['purchase_cost'] == pytest.approx(7.2)
    assert result['calorie_days_met'] == 7
    assert result['protein_days_met'] == 7
    assert result['all_constraints_met']


def test_independent_scorer_rejects_missing_day(catalog, profile, meals):
    assert not score(profile, meals[:-1], catalog)['coverage_valid']


def test_model_errors_stay_in_evaluation_denominator():
    rows = [{'mode': 'agent', 'error': 'offline'}, {'mode': 'agent', 'metrics': {
        'all_constraints_met': True, 'calorie_days_met': 7, 'protein_days_met': 7}, 'model_seconds': 1}]
    result = summarize(rows)['agent']
    assert result['attempted_profiles'] == 2
    assert result['model_errors'] == 1
    assert result['all_constraints_rate'] == 0.5

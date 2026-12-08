from copy import deepcopy
import pytest
from app.core import load_catalog, assess
from app.agent import shortlist
from app.practical import repair_week
from app.schemas import Profile
from evaluation.independent import score, practical_score


def original_catalog():
    catalog = deepcopy(load_catalog())
    catalog['recipes'] = [r for r in catalog['recipes'] if not r['id'].startswith(('fitness:', 'plant:'))]
    return catalog


@pytest.mark.parametrize('minutes', [None, 30])
def test_original_shortlist_miss_recovers_without_lowering_targets(minutes):
    catalog = original_catalog()
    profile = Profile(budget=75, kcal_min=1800, kcal_max=2400, protein_min=90, max_minutes=minutes)
    before = profile.model_dump()
    meals, event = repair_week(profile, [], catalog, shortlist(profile, catalog))
    assert assess(profile, meals, catalog)['passed'], event
    raw = [m.model_dump() for m in meals]
    assert score(before, raw, catalog)['all_constraints_met']
    assert practical_score(before, raw, catalog)['practical_checks_met']
    assert profile.model_dump() == before
    assert event['recovery']['strategy'] == 'diversity_backtracking'


def test_recovery_does_not_relax_budget():
    catalog = original_catalog()
    profile = Profile(budget=0, kcal_min=1800, kcal_max=2400, protein_min=90)
    meals, event = repair_week(profile, [], catalog, shortlist(profile, catalog))
    assert not assess(profile, meals, catalog)['passed']
    assert profile.budget == 0


def test_inadequate_prompt_pool_expands_only_to_eligible_catalog():
    catalog = load_catalog()
    profile = Profile(budget=75, kcal_min=2300, kcal_max=2900, protein_min=110, max_minutes=30)
    tiny = [r for r in catalog['recipes'] if r['id'] == 'tofu-scramble']
    meals, event = repair_week(profile, [], catalog, tiny)
    assert assess(profile, meals, catalog)['passed']
    assert event['candidate_expansion']['from'] == 1
    assert event['candidate_expansion']['to'] > 1
    assert all(next(r for r in catalog['recipes'] if r['id'] == m.recipe_id)['minutes'] <= 30 for m in meals)

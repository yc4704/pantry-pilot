import json
from collections import Counter
from pathlib import Path

import pytest

from app.core import load_catalog, retrieve, assess
from app.agent import shortlist
from app.practical import repair_week
from app.quality import family, portion_options
from app.schemas import Profile
from evaluation.independent import score, practical_score

ROOT = Path(__file__).parents[1]
TARGETS = [(1700, 2300, 90), (1800, 2400, 90), (2000, 2600, 100), (2300, 2900, 110)]


def test_complete_meals_have_reproducible_nutrients_quantities_and_families():
    c = load_catalog()
    lookup = {r['id']: r for r in c['recipes']}
    additions = [r for r in c['recipes'] if r['id'].startswith('fitness:')]
    assert len(additions) == 8
    refs = {f['fdc_id']: f for f in json.loads((ROOT/'data/usda_fitness_reference.json').read_text())['foods']}
    for r in additions:
        base = lookup[r['base_recipe_id']]
        portions = r['base_source_portions']
        assert r['source_servings'] == 1 and r['quantities_complete']
        assert family(r, c) == family(base, c)
        assert portions <= c['meal_quality_policy']['recipes'][base['id']]['max']
        assert portion_options(r, c) == (.75, 1.)
        assert r['authorship'] == 'app-authored complete meal'
        assert r['minutes'] == base['minutes'] + 5
        assert 'estimate' in r['time_basis']
        needs = Counter()
        for row in base['ingredients']:
            needs[row['ingredient_id']] += row['quantity'] * portions / base['source_servings']
        for row in r['addition_evidence']:
            needs[row['ingredient_id']] += row['grams']
            assert c['ingredients'][row['ingredient_id']]['unit'] == 'g'
        actual = {row['ingredient_id']: row['quantity'] for row in r['ingredients']}
        assert actual == pytest.approx(dict(needs))
        for key, value in r['nutrition_per_serving'].items():
            expected = base['nutrition_per_serving'][key] * portions + sum(
                row['grams'] * refs[row['fdc_id']]['per_100g'][key] / 100 for row in r['addition_evidence'])
            assert value == pytest.approx(expected, abs=.00001)


def test_added_foods_do_not_escape_exclusion_or_allergen_filters():
    c = load_catalog()
    for excluded, suffix in [('banana', 'burrito-breakfast'), ('lowfat_milk', 'tofu-breakfast'),
                             ('lowfat_yogurt', 'banana-protein-bowl'),
                             ('chicken_breast_raw', 'stuffed-potato-chicken'),
                             ('black_beans_drained_cup', 'tuna-bean-melt')]:
        assert 'fitness:'+suffix not in {r['id'] for r in retrieve(Profile(excluded_ingredients=[excluded]), c)}
    for allergen, suffix in [('tree_nut', 'turkey-chicken-bowl'), ('wheat', 'tofu-breakfast'),
                            ('milk', 'banana-protein-bowl')]:
        assert 'fitness:'+suffix not in {r['id'] for r in retrieve(Profile(allergens=[allergen]), c)}


@pytest.mark.parametrize('minutes', [None, 30])
@pytest.mark.parametrize('low,high,protein', TARGETS)
def test_screenshot_targets_pass_without_relaxing_constraints(low, high, protein, minutes):
    c = load_catalog()
    p = Profile(budget=75, kcal_min=low, kcal_max=high, protein_min=protein, max_minutes=minutes)
    before = p.model_dump()
    meals, trace = repair_week(p, [], c, shortlist(p, c))
    checked = assess(p, meals, c)
    assert checked['passed'], (trace, checked['violations'])
    raw = [m.model_dump() for m in meals]
    assert score(before, raw, c)['all_constraints_met']
    assert practical_score(before, raw, c)['practical_checks_met']
    assert p.model_dump() == before


@pytest.mark.parametrize('breakfast_logged', [False, True])
def test_training_adjustment_can_replace_remaining_meals_together(breakfast_logged, monkeypatch):
    from datetime import datetime, timezone
    from app import calendar
    from app.checkins import adjustment
    from app.daily import nutrition
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
    c = load_catalog()
    p = Profile(budget=75, kcal_min=1500, kcal_max=2000, protein_min=75, max_minutes=30,
                training_targets={'kcal_min': 2300, 'kcal_max': 2900, 'protein_min': 110})
    meals, _ = repair_week(p, [], c, shortlist(p, c))
    assert assess(p, meals, c)['passed']
    raw = [m.model_dump() for m in meals]
    plan = {'profile': p.model_dump(), 'meals': raw, 'week_start': '2026-11-30',
            'timezone': 'America/New_York', 'version': 1}
    breakfast = next(m for m in meals if m.day == 5 and m.meal == 'breakfast')
    recipe = next(r for r in c['recipes'] if r['id'] == breakfast.recipe_id)
    logs = [{'date': '2026-12-04', 'meal': 'breakfast', 'eaten': nutrition(recipe, breakfast.servings)}] if breakfast_logged else []
    result = adjustment(plan, logs, c, {'date': '2026-12-04', 'id': 'test', 'result': 'extra'}, 5, 'America/New_York', logs)
    assert result['assessment']['passed'], (result['search'], result['assessment']['violations'])
    assert result['profile'] == p.model_dump()
    assert result['day_types'] == {'5': 'training'}
    assert 2300 <= result['projected']['kcal'] <= 2900 and result['projected']['protein_g'] >= 110
    protected = lambda m: m['day'] != 5 or (breakfast_logged and m['meal'] == 'breakfast')
    assert [m for m in result['meals'] if protected(m)] == [m for m in raw if protected(m)]
    assert plan['meals'] == raw  # Only a proposal; saving still requires approval.


def test_runtime_agent_catalog_and_approval_use_new_meals(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from fastapi.testclient import TestClient
    from app import calendar
    from app.main import create_app
    from tests.test_agent import ScriptedModel
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
    p = Profile(budget=75, kcal_min=2300, kcal_max=2900, protein_min=110, max_minutes=30)
    # Model double supplies a structurally valid but unusable draft. The real
    # agent's tool pipeline must recover it using the real production catalog.
    bad = [{'day': d, 'meal': s, 'recipe_id': 'invented', 'servings': 1}
           for d in range(1, 8) for s in ('breakfast', 'lunch', 'dinner')]
    model = ScriptedModel([{'meals': bad}])
    with TestClient(create_app(db_path=tmp_path/'fitness-api.db', model=model)) as client:
        c = client.get('/api/catalog').json()
        assert len([r for r in c['recipes'] if r['id'].startswith('fitness:')]) == 8
        response = client.post('/api/proposals', json={'profile': p.model_dump(), 'week_start': '2026-12-07'})
        assert response.status_code == 200, response.text
        proposal = response.json()
        assert proposal['assessment']['passed']
        assert any(m['recipe_id'].startswith('fitness:') for m in proposal['meals'])
        assert proposal['trace'][0]['weekly_tool_event']['changed_recipes'] > 0
        assert client.get('/api/plans/latest').json() is None
        saved = client.post('/api/proposals/'+proposal['id']+'/approve', json={'confirm': True})
        assert saved.status_code == 200, saved.text
        assert client.get('/api/plans/latest').json()['meals'] == proposal['meals']
        # Manual edits still cannot use two oversized new plates to bypass the cap.
        oversized = [dict(m) for m in proposal['meals']]
        next(m for m in oversized if m['recipe_id'].startswith('fitness:'))['servings'] = 2
        rejected = client.post('/api/proposals/manual', json={'profile': p.model_dump(), 'meals': oversized, 'week_start': '2026-12-07'}).json()
        assert any(v['code'] == 'portion_range' for v in rejected['assessment']['violations'])
        assert client.post('/api/proposals/'+rejected['id']+'/approve', json={'confirm': True}).status_code == 422


def test_added_rice_and_pantry_are_counted_once():
    from app.schemas import Meal
    c = load_catalog()
    p = Profile(pantry=[{'ingredient_id': 'rice_cooked_g', 'quantity': 125, 'unit': 'g'}])
    checked = assess(p, [Meal(day=1, meal='lunch', recipe_id='fitness:tomato-egg-chicken-rice', servings=1)], c)
    rice = next(r for r in checked['groceries'] if r['ingredient_id'] == 'rice_cooked_g')
    assert rice['required'] == 300 and rice['pantry_used'] == 125 and rice['to_buy'] == 175


def test_parent_and_breakfast_variant_cannot_bypass_weekly_family_limit():
    from app.schemas import Meal
    c = load_catalog()
    witness = json.loads((ROOT/'tests/fixtures/breakfast_family_bypass.json').read_text())
    checked = assess(Profile(**witness['profile']), [Meal(**m) for m in witness['meals']], c)
    # This complete week meets every numeric/other practical constraint, but
    # has five burrito-family breakfasts split across two different recipe IDs.
    assert not checked['passed']
    assert {v['code'] for v in checked['violations']} == {'family_repetition'}
    independent = practical_score(witness['profile'], witness['meals'], c)
    assert not independent['practical_checks_met'] and independent['family_repeat_violations'] == 1

import copy
import json
from pathlib import Path

from app.core import assess, load_catalog
from app.schemas import Meal, Profile


def baseline(label='initial'):
    data = json.loads((Path(__file__).parents[1] / 'artifacts/glm-text-smoke-20261203T214102Z.json').read_text(encoding='utf-8'))
    return next(c['result'] for c in data['cases'] if c['case'] == label)


def test_old_numerically_passing_plan_now_fails_practical_checks():
    old = baseline()
    result = assess(Profile(**old['profile']), [Meal(**m) for m in old['meals']], load_catalog())
    codes = {v['code'] for v in result['violations']}
    assert not result['passed']
    assert {'recipe_repetition', 'same_day_repeat', 'portion_range'} <= codes
    assert result['meal_quality']['max_recipe_occurrences'] == 14


def test_soup_and_granola_cannot_become_full_meals_by_scaling():
    old = baseline('changed_requirements')
    result = assess(Profile(**old['profile']), [Meal(**m) for m in old['meals']], load_catalog())
    assert 'standalone_meal' in {v['code'] for v in result['violations']}
    assert result['meal_quality']['passed'] is False


def test_egg_rice_variants_share_repeat_limit_and_show_physical_amounts():
    c = load_catalog()
    meals = [Meal(day=d, meal='lunch', recipe_id=rid, servings=1) for d, rid in enumerate(
        ['cn-cauliflower-rice-egg', 'cn-tomato-rice-egg', 'zucchini-rice-egg', 'cn-cauliflower-rice-egg', 'zucchini-rice-egg'], 1)]
    result = assess(Profile(), meals, c)
    assert 'family_repetition' in {v['code'] for v in result['violations']}
    details = result['meal_quality']['meals'][0]
    rice = next(i for i in details['ingredients'] if i['ingredient_id'] == 'rice_cooked_g')
    assert rice['quantity'] == 250 and rice['unit'] == 'g'


def test_new_unreviewed_recipe_is_not_assumed_practically_valid():
    c = load_catalog()
    r = copy.deepcopy(c['recipes'][0]); r['id'] = 'unreviewed'; c['recipes'].append(r)
    result = assess(Profile(), [Meal(day=1, meal='breakfast', recipe_id='unreviewed', servings=1)], c)
    assert 'portion_policy_missing' in {v['code'] for v in result['violations']}


def test_weekly_repair_finds_diverse_bounded_menu_without_changing_profile():
    from app.practical import repair_week
    c = load_catalog()
    old = baseline()
    p = Profile(**(old['profile'] | {'budget': 100}))
    before = p.model_dump()
    meals, event = repair_week(p, [Meal(**m) for m in old['meals']], c, c['recipes'])
    result = assess(p, meals, c)
    assert result['passed'], result['violations']
    assert result['meal_quality']['max_recipe_occurrences'] <= 4
    assert result['unique_recipes'] >= 6
    assert p.model_dump() == before
    assert event['changed_recipes'] > 0


def test_weekly_repair_reports_narrow_catalog_and_never_relaxes_targets():
    from app.practical import repair_week
    c = load_catalog(); old = baseline('changed_requirements')
    # Preserve the original narrow-catalog regression after adding quick meals.
    new_ids = {r['id'] for name in ('quick_supplement.json', 'internal_batch2.json', 'fitness_supplement.json',
                                   'plant_supplement.json')
               for r in json.loads((Path(__file__).parents[1]/'data'/name).read_text(encoding='utf-8'))['recipes']}
    c['recipes'] = [r for r in c['recipes'] if r['id'] not in new_ids]
    p = Profile(**old['profile'])
    meals, event = repair_week(p, [Meal(**m) for m in old['meals']], c, c['recipes'])
    assert not assess(p, meals, c)['passed']
    assert 'reason' in event
    assert p.max_minutes == 30 and p.budget == 60


def test_portion_repair_does_not_expand_egg_plate_to_meet_targets():
    from app.portions import repair_portions
    c = load_catalog(); old = baseline()
    meals, event = repair_portions(Profile(**old['profile']), [Meal(**m) for m in old['meals']], c)
    assert not assess(Profile(**old['profile']), meals, c)['passed']
    assert event.get('skipped')  # Recipe replacement, not inflation, is needed here.


def test_agent_uses_real_practical_tool_and_reports_recipe_changes():
    from app.agent import run_agent
    from tests.test_agent import ScriptedModel
    c = load_catalog(); old = baseline()
    p = Profile(**old['profile'])
    result = run_agent(p, c, ScriptedModel([{'meals': old['meals']}]))
    assert result['assessment']['passed']
    assert result['trace'][0]['weekly_tool_event']['changed_recipes'] > 0
    # Search now runs before the model; an old-style full-plan response is
    # rejected as an invalid selection without discarding the verified week.
    assert result['trace'][0]['assessment']['passed']
    assert result['execution'] == 'verified_fallback'
    assert result['trace'][1]['error_code'] == 'invalid_choice'
    assert result['assessment']['estimated_purchase_cost'] <= 75


def test_zero_budget_does_not_overwrite_original_draft():
    from app.practical import repair_week
    c = load_catalog(); old = baseline()
    original = [Meal(**m) for m in old['meals']]
    changed, event = repair_week(Profile(budget=0), original, c, c['recipes'])
    assert changed == original
    assert event['changed_recipes'] == 0
    assert 'did not find' in event['reason']


def test_independent_quality_audit_agrees_on_old_failures_and_repaired_week():
    from evaluation.independent import practical_score
    from app.practical import repair_week
    c = load_catalog(); old = baseline(); p = Profile(**old['profile'])
    # This regression checks the original rice/egg plates and their original caps.
    # New complete plates have independently reviewed additions and their own tests.
    c['recipes'] = [r for r in c['recipes'] if not r['id'].startswith(('fitness:', 'plant:'))]
    before = practical_score(p.model_dump(), old['meals'], c)
    assert not before['practical_checks_met']
    assert before['max_hardboiled_eggs_per_meal'] == 5.5
    assert before['max_cooked_rice_g_per_meal'] == 687.5
    meals, _ = repair_week(p, [Meal(**m) for m in old['meals']], c, c['recipes'])
    after = practical_score(p.model_dump(), [m.model_dump() for m in meals], c)
    assert after['practical_checks_met']
    assert after['max_hardboiled_eggs_per_meal'] <= 2
    assert after['max_cooked_rice_g_per_meal'] <= 250


def test_manual_and_stale_approval_cannot_bypass_practical_checks(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.store import Store
    from tests.test_agent import ScriptedModel
    old = baseline(); path = tmp_path / 'state.db'
    app = create_app(db_path=path, model=ScriptedModel([]))
    with TestClient(app) as client:
        payload = {'profile': old['profile'], 'meals': old['meals']}
        response = client.post('/api/proposals/manual', json=payload)
        assert response.status_code == 200
        assert not response.json()['assessment']['passed']
        stale = Store(path).create({**payload, 'assessment': {'passed': True}})
        assert client.post('/api/proposals/' + stale['id'] + '/approve', json={'confirm': True}).status_code == 422
        assert client.get('/api/plans/latest').json() is None


def test_historical_saved_plan_is_rechecked_without_rewriting_history(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.store import Store
    from tests.test_agent import ScriptedModel
    old = baseline(); path = tmp_path / 'old.db'; store = Store(path)
    saved = store.approve(store.create(old)['id'])
    assert saved['assessment']['passed']
    with TestClient(create_app(db_path=path, model=ScriptedModel([]))) as client:
        current = client.get('/api/plans/latest').json()
        assert not current['assessment']['passed']
        assert current['status'] == 'needs_changes'
        assert current['meals'] == saved['meals']
    assert Store(path).latest()['assessment']['passed']  # historical payload is untouched

"""Stage 5d: ranked change-meal list, "Save anyway" off-target days, and changing future meals."""
from copy import deepcopy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import calendar
from app.main import create_app


def recipe(base, key, kcal, protein, *, rows=None, source=None, minutes=30, allergens=('egg',)):
    r = deepcopy(base)
    r.update(id=key, title=f'Dish {key}', minutes=minutes, meal_types=['dinner'], allergens=list(allergens),
             nutrition_per_serving={'kcal': kcal, 'protein_g': protein, 'carbs_g': 60, 'fat_g': 15})
    if rows is not None:
        r['ingredients'] = rows
    if source:
        r['source'] = source
    return r


@pytest.fixture
def app5d(tmp_path, catalog, profile, meals, monkeypatch):
    # Thursday 2026-12-03, noon in New York.
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    catalog = deepcopy(catalog)
    catalog['ingredients'].update({
        'beef_85_raw_g': {'name': 'Ground beef', 'unit': 'g', 'price_per_unit': 0.001, 'allergens': []},
        'peanut_butter': {'name': 'Peanut butter', 'unit': 'g', 'price_per_unit': 0.001, 'allergens': ['peanut']},
        'basil_fresh': {'name': 'Fresh basil', 'unit': 'g', 'price_per_unit': 0.001, 'allergens': []},
        'saffron': {'name': 'Saffron', 'unit': 'g', 'price_per_unit': 50, 'allergens': []},
    })
    base = catalog['recipes'][0]
    rice_egg = deepcopy(base['ingredients'])
    catalog['recipes'] += [
        recipe(base, 'fit-a', 500, 30, minutes=15),
        recipe(base, 'fit-b', 480, 25),
        recipe(base, 'mine-dish', 520, 28, source='user'),
        recipe(base, 'beef', 500, 30, rows=rice_egg + [{'ingredient_id': 'beef_85_raw_g', 'quantity': 100, 'unit': 'g'}]),
        recipe(base, 'nutty', 500, 30, allergens=('egg', 'peanut'),
               rows=rice_egg + [{'ingredient_id': 'peanut_butter', 'quantity': 30, 'unit': 'g'}]),
        recipe(base, 'pricey', 500, 30, rows=rice_egg + [{'ingredient_id': 'saffron', 'quantity': 10, 'unit': 'g'}]),
        recipe(base, 'heavy', 3000, 100),   # even ¼ serving is 750 kcal: over
        recipe(base, 'thin', 500, 0),       # no protein: the day stays short
        recipe(base, 'basil', 500, 30, rows=rice_egg + [{'ingredient_id': 'basil_fresh', 'quantity': 10, 'unit': 'g'}]),
    ]
    profile = {**profile, 'allergens': ['peanut'], 'diet_style': 'vegetarian', 'dislikes': ['basil']}
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db'))
    data = {'profile': profile, 'meals': meals, 'week_start': '2026-11-30', 'timezone': 'America/New_York'}
    p = client.post('/api/proposals/manual', json=data).json()
    assert p['assessment']['passed'], p['assessment']['violations']
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200
    return client, data


def req(**kw):
    return {'date': '2026-12-03', 'timezone': 'America/New_York', 'meal': 'dinner', 'plan_version': 1, **kw}


def options(client, **kw):
    r = client.post('/api/proposals/replace-options', json=req(**kw))
    assert r.status_code == 200, r.text
    return r.json()


def version(client):
    return client.get('/api/plans/latest').json()['version']


def approve(client, p):
    return client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True})


def test_groups_order_and_exclusions(app5d):
    client, _ = app5d
    body = options(client)
    ids = [o['recipe_id'] for o in body['options']]
    # Allergens, diet style and budget-breaking dishes never appear; neither does the current dish.
    assert not {'nutty', 'beef', 'pricey', 'rice-egg'} & set(ids)
    groups = {g: [o['recipe_id'] for o in rows] for g, rows in body['groups'].items()}
    assert groups['mine'] == ['mine-dish']
    assert set(groups['other']) == {'fit-a', 'fit-b'}
    assert set(groups['off']) == {'heavy', 'thin', 'basil'}
    assert ids == groups['mine'] + groups['other'] + groups['off']
    by = {o['recipe_id']: o for o in body['options']}
    assert by['mine-dish']['recommended'] and by['mine-dish']['source'] == 'user'
    assert not any(o['recommended'] for o in body['options'][1:])
    assert by['heavy']['status'] == 'over' and by['heavy']['over_kcal'] == 150 and by['heavy']['servings'] == 0.25
    assert by['thin']['status'] == 'under' and by['thin']['protein_short'] == 10
    assert by['basil']['status'] == 'fits' and by['basil']['disliked'] == ['basil']
    # Within "other", the dish nearest the middle of the window comes first.
    assert groups['other'][0] == 'fit-a'
    assert body['day_target'] == {'kcal_min': 1400, 'kcal_max': 1600, 'protein_min': 50}


def test_option_servings_match_replace_meal(app5d):
    client, _ = app5d
    for o in options(client)['options']:
        p = client.post('/api/proposals/replace-meal', json=req(recipe_id=o['recipe_id'], accept_off_target=o['status'] != 'fits')).json()
        assert p['replacement_found'], o['recipe_id']
        changed = next(m for m in p['meals'] if m['day'] == 4 and m['meal'] == 'dinner')
        assert changed == {'day': 4, 'meal': 'dinner', 'recipe_id': o['recipe_id'], 'servings': o['servings']}
        assert p['assessment']['projected']['kcal'] == o['day_kcal']
        assert p['assessment']['passed']


@pytest.mark.parametrize(('recipe_id', 'reason'), [
    ('heavy', '150 kcal over'),
    ('pricey', 'Estimated purchase cost'),
    ('nutty', 'Contains excluded allergen: peanut'),
    ('beef', 'vegetarian'),
])
def test_named_swap_explains_why_a_dish_cannot_replace_the_meal(app5d, recipe_id, reason):
    client, _ = app5d
    response = client.post('/api/proposals/replace-meal', json=req(recipe_id=recipe_id))
    assert response.status_code == 200
    proposal = response.json()
    assert not proposal['replacement_found']
    assert reason in proposal['search']['reason']


def test_window_counts_logged_meals_as_eaten(app5d):
    client, _ = app5d
    assert client.put('/api/meal-logs', json=req(meal='breakfast', portion=0.5)).status_code == 200
    body = options(client)
    assert body['eaten'] == {'kcal': 250, 'protein_g': 10}
    assert body['other_meals'] == {'kcal': 500, 'protein_g': 20}
    assert body['window'] == {'kcal_min': 650, 'kcal_max': 850, 'protein_min': 20}
    fit = next(o for o in body['options'] if o['recipe_id'] == 'fit-a')
    assert 650 <= fit['kcal'] <= 850 and fit['day_kcal'] == 250 + 500 + fit['kcal']


def test_off_target_only_when_the_user_chooses_it(app5d):
    client, _ = app5d
    # Picking an off-target dish without "Save anyway" creates nothing approvable.
    p = client.post('/api/proposals/replace-meal', json=req(recipe_id='heavy')).json()
    assert not p['replacement_found'] and p['status'] == 'needs_changes' and p['off_target_days'] == {}
    assert approve(client, p).status_code in (409, 422)
    # A plain swap (chat) never lands on an off-target dish.
    plain = client.post('/api/proposals/replace-meal', json=req()).json()
    assert plain['replacement_found'] and not plain['user_accepted'] and plain['off_target_days'] == {}
    # "Save anyway".
    p = client.post('/api/proposals/replace-meal', json=req(recipe_id='heavy', accept_off_target=True)).json()
    assert p['replacement_found'] and p['user_accepted'] and p['assessment']['passed']
    assert {v['code'] for v in p['assessment']['accepted_deviations']} <= {'calories', 'protein', 'meal_energy'}
    assert approve(client, p).status_code == 200
    week = client.get('/api/plans/week', params={'week_start': '2026-11-30', 'timezone': 'America/New_York'}).json()
    assert week['plan']['off_target_days']['4']['reason'] == '150 kcal over'
    assert week['plan']['assessment']['passed'] and week['plan']['assessment']['off_target_days'] == [4]
    today = client.get('/api/today', params={'date': '2026-12-03', 'timezone': 'America/New_York'}).json()
    assert today['off_target']['meal'] == 'dinner' and today['violations'] == []


@pytest.mark.parametrize('key', ['nutty', 'beef', 'pricey'])
def test_save_anyway_never_waives_allergen_diet_or_budget(app5d, key):
    client, _ = app5d
    p = client.post('/api/proposals/replace-meal', json=req(recipe_id=key, accept_off_target=True)).json()
    assert not p['replacement_found'] and not p['user_accepted']
    assert approve(client, p).status_code in (409, 422)
    assert version(client) == 1


def test_options_never_accept_off_target(app5d):
    client, _ = app5d
    r = client.post('/api/proposals/replace-options', json=req(accept_off_target=True))
    assert r.status_code == 422


def test_accepted_day_carries_over_and_is_voided_when_that_day_changes(app5d):
    client, data = app5d
    p = client.post('/api/proposals/replace-meal', json=req(recipe_id='heavy', accept_off_target=True)).json()
    assert approve(client, p).status_code == 200
    # Change Friday (a future day): Thursday's choice is kept.
    friday = client.post('/api/proposals/replace-meal', json=req(date='2026-12-04', plan_version=2, recipe_id='fit-a')).json()
    assert friday['replacement_found'] and friday['assessment']['passed']
    assert approve(client, friday).status_code == 200
    plan = client.get('/api/plans/latest').json()
    assert set(plan['off_target_days']) == {'4'}
    # Resize a Saturday meal through the manual path: still kept.
    meals = deepcopy(plan['meals'])
    next(m for m in meals if m['day'] == 6 and m['meal'] == 'lunch')['servings'] = 1.1
    manual = client.post('/api/proposals/manual', json={**data, 'meals': meals}).json()
    assert manual['assessment']['passed'] and set(manual['off_target_days']) == {'4'}
    # Resize Thursday's lunch: the day changed, so the choice no longer covers it.
    meals = deepcopy(plan['meals'])
    next(m for m in meals if m['day'] == 4 and m['meal'] == 'lunch')['servings'] = 1.1
    manual = client.post('/api/proposals/manual', json={**data, 'meals': meals}).json()
    assert not manual['assessment']['passed'] and manual['off_target_days'] == {}
    assert approve(client, manual).status_code in (409, 422)


def test_search_and_filters(app5d):
    client, data = app5d
    assert [o['recipe_id'] for o in options(client, query='fresh BASIL')['options']] == ['basil']
    assert {o['recipe_id'] for o in options(client, query='dish fit')['options']} == {'fit-a', 'fit-b'}
    assert [o['recipe_id'] for o in options(client, filter='mine')['options']] == ['mine-dish']
    assert [o['recipe_id'] for o in options(client, filter='quick')['options']] == ['fit-a']
    # On shelf uses the current pantry: rice and eggs are stocked, basil is not (2 of 3 < 75%).
    assert client.put('/api/profile', json={'version': 0, 'profile': {**data['profile'], 'pantry': [
        {'ingredient_id': 'rice', 'quantity': 2000, 'unit': 'g'}, {'ingredient_id': 'egg', 'quantity': 30, 'unit': 'count'}]}}).status_code == 200
    shelf = options(client, filter='on_shelf')['options']
    assert shelf and 'basil' not in {o['recipe_id'] for o in shelf}
    assert all(o['pantry_coverage']['have'] / o['pantry_coverage']['total'] >= .75 for o in shelf)
    assert client.post('/api/proposals/replace-options', json=req(filter='cheap')).status_code == 422


def test_future_days_change_but_do_not_log(app5d):
    client, _ = app5d
    future = client.get('/api/today', params={'date': '2026-12-05', 'timezone': 'America/New_York'}).json()
    assert future['changeable'] and not future['editable'] and len(future['meals']) == 3
    past = client.get('/api/today', params={'date': '2026-12-02', 'timezone': 'America/New_York'}).json()
    assert not past['changeable'] and not past['editable']
    assert options(client, date='2026-12-05')['options']
    assert client.put('/api/meal-logs', json=req(date='2026-12-05', meal='dinner', portion=1)).status_code == 409
    assert client.post('/api/proposals/replace-options', json=req(date='2026-12-02')).status_code == 409


def test_log_more_than_planned_is_recorded_even_over_target(app5d):
    client, _ = app5d
    # Breakfast is 1 serving (500 kcal, 20 g protein); she ate three times that.
    r = client.put('/api/meal-logs', json=req(meal='breakfast', portion=3))
    assert r.status_code == 200, r.text
    log = r.json()
    assert log['eaten']['kcal'] == 1500 and log['eaten']['protein_g'] == 60
    # Three servings' worth comes off the shelf (100 g rice and 1 egg per serving).
    used = {row['ingredient_id']: row['amount'] for row in log['pantry_used']}
    assert used == {'rice': 300, 'egg': 3}
    today = client.get('/api/today', params={'date': '2026-12-03', 'timezone': 'America/New_York'}).json()
    assert today['eaten']['kcal'] == 1500 and any(v['code'] == 'calories' for v in today['violations'])
    # Changing dinner still works: every option is over, and the user may keep one by choice.
    body = options(client)
    assert body['options'] and not body['groups']['mine'] and not body['groups']['other']
    pick = body['options'][0]
    p = client.post('/api/proposals/replace-meal', json=req(recipe_id=pick['recipe_id'], accept_off_target=True)).json()
    assert p['replacement_found'] and p['assessment']['passed']
    # Back to the planned amount.
    assert client.put('/api/meal-logs', json=req(meal='breakfast', portion=1, plan_version=1)).json()['eaten']['kcal'] == 500


def test_off_target_today_does_not_lock_later_days(app5d):
    client, _ = app5d
    # Today (Thursday) ends under target: dinner logged at a quarter, 1125 kcal < 1400.
    assert client.put('/api/meal-logs', json=req(meal='dinner', portion=0.25)).status_code == 200
    later = options(client, date='2026-12-05')
    assert later['options'] and any(o['status'] == 'fits' for o in later['options'])
    r = client.post('/api/proposals/replace-meal', json=req(date='2026-12-05', recipe_id='fit-a'))
    assert r.status_code == 200, r.text
    p = r.json()
    assert p['replacement_found'] and p['status'] == 'ready_for_review'
    # Today's shortfall is reported as carried, never hidden or counted against Saturday.
    carried = p['assessment']['carried_deviations']
    assert {v['day'] for v in carried} == {4} and {v['code'] for v in carried} == {'calories', 'protein'}
    assert approve(client, p).status_code == 200
    # A change to today itself is still judged on today.
    r = client.post('/api/proposals/replace-meal', json=req(meal='lunch', recipe_id='fit-b', plan_version=2))
    assert r.status_code == 200 and not r.json()['assessment']['carried_deviations']

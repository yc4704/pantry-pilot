"""Meal logs deduct from the settings pantry; portion changes and undo restore exactly."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def spiced(catalog):
    catalog['ingredients']['salt'] = {'name': 'Salt', 'unit': 'tsp', 'price_per_unit': 0.01, 'allergens': []}
    catalog['recipes'][0]['ingredients'].append({'ingredient_id': 'salt', 'quantity': 1, 'unit': 'tsp'})
    return catalog


@pytest.fixture
def client(tmp_path, spiced, monkeypatch):
    from app import calendar
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    monkeypatch.setenv('APP_TIMEZONE', 'America/New_York')
    return TestClient(create_app(catalog=spiced, db_path=tmp_path / 'pantry.db'))


def approve(client, profile, meals):
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30'})
    assert proposal.status_code == 200, proposal.text
    response = client.post(f'/api/proposals/{proposal.json()["id"]}/approve', json={'confirm': True})
    assert response.status_code == 200, response.text
    return response.json()


def log(client, portion=1, version=1):
    return client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': 'breakfast',
                                              'portion': portion, 'plan_version': version})


def undo(client, version=1):
    return client.delete(f'/api/meal-logs?date=2026-12-03&meal=breakfast&plan_version={version}')


def pantry(client):
    return {i['ingredient_id']: i['quantity'] for i in client.get('/api/pantry').json()['items']}


def with_pantry(profile, items):
    return {**profile, 'pantry': [{'ingredient_id': k, 'quantity': q, 'unit': u} for k, q, u in items]}


def test_full_portion_deducts(client, profile, meals):
    approve(client, profile, meals)
    body = log(client).json()
    # Fixture: 200 g rice and 2 eggs for 2 source servings, 1 planned serving, full portion.
    assert pantry(client) == {'rice': 400, 'egg': 4}
    assert body['pantry_used'] == [{'ingredient_id': 'rice', 'amount': 100, 'unit': 'g'},
                                   {'ingredient_id': 'egg', 'amount': 1, 'unit': 'count'}]
    assert client.get('/api/pantry').json()['version'] == 1
    assert client.get('/api/meal-logs').json()[0] == body


def test_amount_scales_with_planned_servings(client, profile, meals):
    resized = [dict(m, servings=2) if (m['day'], m['meal']) == (4, 'breakfast') else m for m in meals]
    approve(client, dict(profile, kcal_max=2100), resized)
    log(client, portion=0.5)
    assert pantry(client) == {'rice': 400, 'egg': 4}


def test_portion_change_restores_then_deducts(client, profile, meals):
    approve(client, profile, meals)
    log(client)
    body = log(client, portion=0.75).json()
    assert pantry(client) == {'rice': 425, 'egg': 4.25}
    assert body['pantry_used'][0] == {'ingredient_id': 'rice', 'amount': 75, 'unit': 'g'}


def test_undo_restores_exactly(client, profile, meals):
    approve(client, profile, meals)
    before = client.get('/api/pantry').json()['items']
    log(client, portion=0.25)
    response = undo(client)
    assert response.status_code == 200
    assert response.json()['pantry_restored'][0] == {'ingredient_id': 'rice', 'amount': 25, 'unit': 'g'}
    assert client.get('/api/pantry').json()['items'] == before
    assert client.get('/api/today').json()['eaten']['kcal'] == 0


def test_missing_ingredient_is_skipped(client, profile, meals):
    approve(client, with_pantry(profile, [('rice', 500, 'g')]), meals)
    body = log(client).json()
    assert pantry(client) == {'rice': 400}
    assert [row['ingredient_id'] for row in body['pantry_used']] == ['rice']


def test_shortfall_is_clamped_and_emptied_item_returns_on_undo(client, profile, meals):
    approve(client, with_pantry(profile, [('rice', 500, 'g'), ('egg', 0.5, 'count')]), meals)
    body = log(client).json()
    assert pantry(client) == {'rice': 400}
    assert {'ingredient_id': 'egg', 'amount': 0.5, 'unit': 'count'} in body['pantry_used']
    undo(client)
    assert pantry(client) == {'rice': 500, 'egg': 0.5}


def test_spices_are_untouched(client, profile, meals):
    approve(client, with_pantry(profile, [('rice', 500, 'g'), ('egg', 5, 'count'), ('salt', 3, 'tsp')]), meals)
    body = log(client).json()
    assert pantry(client)['salt'] == 3
    assert all(row['ingredient_id'] != 'salt' for row in body['pantry_used'])


def test_stale_plan_version_leaves_pantry_unchanged(client, profile, meals):
    approve(client, profile, meals)
    before = client.get('/api/pantry').json()
    assert log(client, version=2).status_code == 409
    assert client.get('/api/pantry').json() == before
    log(client)
    assert undo(client, version=2).status_code == 409
    assert pantry(client) == {'rice': 400, 'egg': 4}


def test_pantry_editor_must_refetch_after_log(client, profile, meals):
    approve(client, profile, meals)
    stale = client.get('/api/pantry').json()
    log(client)
    assert client.put('/api/pantry', json={'version': stale['version'], 'items': stale['items']}).status_code == 409
    fresh = client.get('/api/pantry').json()
    assert client.put('/api/pantry', json={'version': fresh['version'], 'items': fresh['items']}).status_code == 200

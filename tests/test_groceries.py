"""GET /api/groceries: approved plan's unlogged meals from today on, against the current pantry."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path, catalog, monkeypatch):
    from app import calendar
    # Thursday 2026-12-03 in New York: days 4–7 remain, 12 meals.
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    monkeypatch.setenv('APP_TIMEZONE', 'America/New_York')
    return TestClient(create_app(catalog=catalog, db_path=tmp_path / 'groceries.db'))


def approve(client, profile, meals):
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30'}).json()
    assert client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': True}).status_code == 200


def groceries(client, **params):
    response = client.get('/api/groceries', params={'week_start': '2026-11-30', **params})
    assert response.status_code == 200, response.text
    return response.json()


def rows(body):
    return {row['ingredient_id']: row for row in body['groceries']}


def test_no_plan_is_empty(client):
    body = groceries(client)
    assert body['plan_version'] is None and body['groceries'] == [] and body['estimated_purchase_cost'] == 0


def test_counts_only_meals_from_today(client, profile, meals):
    approve(client, profile, meals)
    body = groceries(client)
    assert body['plan_version'] == 1 and len(body['meals']) == 12
    assert {m['date'] for m in body['meals']} == {'2026-12-03', '2026-12-04', '2026-12-05', '2026-12-06'}
    rice, egg = rows(body)['rice'], rows(body)['egg']
    assert (rice['required'], rice['pantry_used'], rice['to_buy']) == (1200, 500, 700)
    assert (egg['required'], egg['pantry_used'], egg['to_buy']) == (12, 5, 7)
    assert body['estimated_purchase_cost'] == 3.15
    assert body['budget'] == profile['budget']
    assert rice['meals'][0] == {'date': '2026-12-03', 'meal': 'breakfast', 'recipe_id': 'rice-egg'}


def test_logged_meal_drops_out_and_pantry_is_current(client, profile, meals):
    approve(client, profile, meals)
    assert client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': 'breakfast', 'portion': 1,
                                              'plan_version': 1}).status_code == 200
    body = groceries(client)
    assert len(body['meals']) == 11
    rice = rows(body)['rice']
    # The log took 100 g off the shelf and removed 100 g of need.
    assert (rice['required'], rice['pantry_used'], rice['to_buy']) == (1100, 400, 700)


def test_putting_shopping_on_shelf_shrinks_list(client, profile, meals):
    approve(client, profile, meals)
    pantry = client.get('/api/pantry').json()
    items = [dict(i, quantity=i['quantity'] + 700) if i['ingredient_id'] == 'rice' else i for i in pantry['items']]
    assert client.put('/api/pantry', json={'version': pantry['version'], 'items': items}).status_code == 200
    body = groceries(client)
    assert rows(body)['rice']['to_buy'] == 0
    assert body['estimated_purchase_cost'] == 1.75
    # The approved plan's frozen pantry is unchanged.
    assert client.get('/api/plans/latest').json()['profile']['pantry'] == profile['pantry']


def test_past_week_has_nothing_left(client, profile, meals):
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-23'}).json()
    assert client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': True}).status_code == 200
    body = groceries(client, week_start='2026-11-23')
    assert body['plan_version'] == 1 and body['meals'] == [] and body['groceries'] == []


@pytest.mark.parametrize('params', [{'week_start': '2026-12-01'}, {'week_start': 'soon'}, {'timezone': 'Mars/Olympus'}])
def test_bad_params(client, params):
    assert client.get('/api/groceries', params={'week_start': '2026-11-30', **params}).status_code == 422

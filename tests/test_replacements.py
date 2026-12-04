from copy import deepcopy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app import calendar


@pytest.fixture
def setup(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    catalog = deepcopy(catalog)
    other = deepcopy(catalog['recipes'][0])
    other.update(id='alternative', title='Alternative meal')
    catalog['recipes'].append(other)
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db'))
    data = {'profile': profile, 'meals': meals, 'week_start': '2026-11-30', 'timezone': 'America/New_York'}
    p = client.post('/api/proposals/manual', json=data).json()
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200
    return client, data


def request(**kw):
    return {'date': '2026-12-03', 'timezone': 'America/New_York', 'meal': 'dinner', 'plan_version': 1, **kw}


def test_replace_one_slot_and_explicit_approval(setup):
    client, data = setup
    p = client.post('/api/proposals/replace-meal', json=request()).json()
    assert p['status'] == 'ready_for_review'
    assert len(p['changes']) == 1
    assert client.get('/api/plans/latest').json()['version'] == 1
    changed = [m for m in p['meals'] if m not in data['meals']]
    assert changed == [{'day': 4, 'meal': 'dinner', 'recipe_id': 'alternative', 'servings': 1.0}]
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200


@pytest.mark.parametrize('mutation', ['log', 'settings'])
def test_replacement_stale_observations(setup, mutation):
    client, data = setup
    p = client.post('/api/proposals/replace-meal', json=request()).json()
    if mutation == 'log':
        assert client.put('/api/meal-logs', json=request(meal='breakfast', portion=1)).status_code == 200
    else:
        assert client.put('/api/profile', json={'version': 0, 'profile': data['profile']}).status_code == 200
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 409


def test_logged_and_past_slots_blocked_even_manual_path(setup):
    client, data = setup
    assert client.put('/api/meal-logs', json=request(meal='breakfast', portion=1)).status_code == 200
    assert client.post('/api/proposals/replace-meal', json=request(meal='breakfast')).status_code == 409
    assert client.post('/api/proposals/replace-meal', json=request(date='2026-12-02')).status_code == 409
    for day, slot in [(4, 'breakfast'), (3, 'dinner')]:
        changed = deepcopy(data)
        next(m for m in changed['meals'] if m['day'] == day and m['meal'] == slot)['recipe_id'] = 'alternative'
        draft = client.post('/api/proposals/manual', json=changed).json()
        assert client.post('/api/proposals/' + draft['id'] + '/approve', json={'confirm': True}).status_code == 409


def test_unknown_recipe_and_wrong_version(setup):
    client, _ = setup
    assert client.post('/api/proposals/replace-meal', json=request(recipe_id='invented')).status_code == 422
    assert client.post('/api/proposals/replace-meal', json=request(plan_version=2)).status_code == 409


def test_past_nutrition_deviation_does_not_block_today(setup):
    client, _ = setup
    client.put('/api/meal-logs', json=request(meal='breakfast', portion=0.5))
    # Next day: yesterday's intake cannot be rewritten, but today's valid replacement can be saved.
    calendar.utc_now = lambda: datetime(2026, 12, 4, 17, tzinfo=timezone.utc)
    p = client.post('/api/proposals/replace-meal', json=request(date='2026-12-04')).json()
    assert p['assessment']['passed']
    assert p['assessment']['historical_deviations']
    assert client.post('/api/proposals/' + p['id'] + '/approve', json={'confirm': True}).status_code == 200

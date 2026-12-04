from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app import calendar


def test_settings_independent_versioned_persistent(tmp_path, catalog, profile):
    path = tmp_path / 'state.db'
    client = TestClient(create_app(catalog=catalog, db_path=path))
    initial = client.get('/api/profile').json()
    assert initial['version'] == 0 and initial['source'] == 'default'
    saved = client.put('/api/profile', json={'version': 0, 'profile': profile})
    assert saved.status_code == 200
    assert client.get('/api/plans/latest').json() is None
    assert client.put('/api/pantry', json={'version': 0, 'items': []}).status_code == 409
    inventory = client.put('/api/pantry', json={'version': 1, 'items': []})
    assert inventory.status_code == 200 and inventory.json()['version'] == 2
    restored = TestClient(create_app(catalog=catalog, db_path=path)).get('/api/profile').json()
    assert restored['profile']['budget'] == profile['budget']
    assert restored['profile']['pantry'] == []
    assert client.put('/api/pantry', json={'version': 2, 'items': [{'ingredient_id': 'egg', 'unit': 'g', 'quantity': 1}]}).status_code == 422
    assert client.get('/api/profile').json()['version'] == 2


def test_week_query_never_returns_other_week(tmp_path, catalog, profile, meals, monkeypatch):
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 17, tzinfo=timezone.utc))
    client = TestClient(create_app(catalog=catalog, db_path=tmp_path / 'state.db'))
    for week in ('2026-11-30', '2026-12-07'):
        draft = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': week}).json()
        assert client.post('/api/proposals/' + draft['id'] + '/approve', json={'confirm': True}).status_code == 200
    assert client.get('/api/plans/week?week_start=2026-11-30').json()['plan']['version'] == 1
    assert client.get('/api/plans/week?week_start=2026-12-07').json()['plan']['version'] == 2
    assert client.get('/api/plans/week?week_start=2026-12-14').json()['plan'] is None
    assert client.get('/api/plans/week?week_start=2026-12-01').status_code == 422
    assert client.get('/api/profile').json()['source'] == 'latest_plan'

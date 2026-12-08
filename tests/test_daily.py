from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import Store


@pytest.fixture
def daily(tmp_path, catalog, monkeypatch):
    from app import calendar
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    monkeypatch.setenv('APP_TIMEZONE', 'America/New_York')
    path = tmp_path / 'daily.db'
    return TestClient(create_app(catalog=catalog, db_path=path)), path


def approve(client, profile, meals, week='2026-11-30'):
    response = client.post('/api/proposals/manual', json={
        'profile': profile, 'meals': meals, 'week_start': week})
    assert response.status_code == 200, response.text
    proposal = response.json()
    response = client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': True})
    assert response.status_code == 200, response.text
    return response.json()


def log(client, version=1, portion=0.5, day='2026-12-03', **extra):
    return client.put('/api/meal-logs', json={
        'date': day, 'meal': 'breakfast', 'portion': portion, 'plan_version': version, **extra})


def test_old_request_gets_dated_without_changing_legacy(daily, profile, meals):
    client, path = daily
    old = Store(path).create({'profile': profile, 'meals': meals, 'assessment': {'passed': True}})
    Store(path).approve(old['id'])
    assert client.get('/api/today').json()['plan_status'] == 'undated'
    assert 'week_start' not in client.get('/api/plans/latest').json()
    assert log(client).status_code == 409
    proposal = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals}).json()
    assert proposal['week_start'] == '2026-11-30'
    assert proposal['timezone'] == 'America/New_York'
    assert proposal['kind'] == 'week_plan'


def test_today_none_draft_approved(daily, profile, meals):
    client, _ = daily
    assert client.get('/api/today').json()['plan_status'] == 'none'
    assert log(client).status_code == 409
    client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals})
    body = client.get('/api/today').json()
    assert body['plan_status'] == 'draft' and body['editable'] is False
    approve(client, profile, meals)
    body = client.get('/api/today').json()
    assert body['day'] == 4 and body['plan_status'] == 'approved'
    assert body['planned']['kcal'] == 1500
    assert body['eaten']['kcal'] == 0
    assert body['meals'][0]['eaten'] is None
    assert body['targets']['kcal_display'] == 1500
    assert body['day_type'] == 'rest' and body['day_type_source'] == 'profile'


@pytest.mark.parametrize('extra', [{'week_start': '2026-12-01'}, {'week_start': '2026-02-30'},
                                  {'week_start': '20261130'}, {'timezone': 'Mars/Olympus'}])
def test_bad_calendar_fields(daily, profile, meals, extra):
    client, _ = daily
    assert client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, **extra}).status_code == 422


def test_local_midnight_and_dst(daily, monkeypatch):
    from app import calendar
    client, _ = daily
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 2, tzinfo=timezone.utc))
    assert client.get('/api/today').json()['date'] == '2026-12-02'
    assert client.get('/api/today?timezone=Asia/Shanghai').json()['date'] == '2026-12-03'
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 3, 9, 4, 30, tzinfo=timezone.utc))
    assert client.get('/api/today').json()['date'] == '2026-03-09'


def test_logs_snapshot_update_restart_undo(daily, profile, meals, catalog):
    client, path = daily
    saved = approve(client, profile, meals)
    result = log(client).json()
    assert result['eaten']['kcal'] == 250
    assert result['plan_version'] == saved['version']
    assert result['logged_at'].endswith('+00:00')
    assert log(client, portion=0.75).json()['eaten']['kcal'] == 375
    assert len(client.get('/api/meal-logs?date=2026-12-03').json()) == 1
    restarted = TestClient(create_app(catalog=catalog, db_path=path))
    assert restarted.get('/api/today').json()['eaten']['kcal'] == 375
    assert restarted.get('/api/plans/latest').json()['profile']['pantry'] == saved['profile']['pantry']
    response = client.delete('/api/meal-logs?date=2026-12-03&meal=breakfast&plan_version=1')
    assert response.status_code == 200
    assert client.get('/api/today').json()['eaten']['kcal'] == 0
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_snapshot_survives_plan_and_catalog_changes(daily, profile, meals, catalog):
    client, _ = daily
    approve(client, profile, meals)
    original = log(client).json()
    changed = [dict(m, servings=1.5 if m['day'] == 4 and m['meal'] == 'lunch' else 1) for m in meals]
    approve(client, dict(profile, kcal_max=1800), changed)
    assert log(client, version=1).status_code == 409
    catalog['recipes'][0]['nutrition_per_serving']['kcal'] = 700
    body = client.get('/api/today').json()
    assert body['meals'][0]['planned']['kcal'] == 700
    assert body['meals'][0]['eaten']['kcal'] == original['eaten']['kcal']
    updated = log(client, version=2, portion=1).json()
    assert updated['planned_servings'] == 1 and updated['eaten']['kcal'] == 500
    assert updated['plan_version'] == 1
    assert client.delete('/api/meal-logs?date=2026-12-03&meal=breakfast&plan_version=1').status_code == 409


@pytest.mark.parametrize('portion', [0, 0.3, 1.1, 2.5, 4, True])
def test_invalid_portions(daily, profile, meals, portion):
    client, _ = daily
    approve(client, profile, meals)
    assert log(client, portion=portion).status_code == 422


def test_invalid_dates_history_and_versions(daily, profile, meals):
    client, _ = daily
    approve(client, profile, meals)
    assert log(client, day='2026-12-02').status_code == 409
    assert log(client, day='2026-12-04').status_code == 409
    assert log(client, day='2026-02-30').status_code == 422
    assert client.get('/api/today?date=20261203').status_code == 422
    assert client.get('/api/today?timezone=NoSuchZone').status_code == 422
    assert log(client, version=9).status_code == 409
    assert client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': 'breakfast', 'portion': 1}).status_code == 422
    assert client.delete('/api/meal-logs?date=2026-12-02&meal=breakfast&plan_version=1').status_code == 409


def test_week_isolation(daily, profile, meals):
    client, _ = daily
    approve(client, profile, meals)
    log(client)
    approve(client, profile, meals, week='2026-12-07')
    body = client.get('/api/today').json()
    assert body['plan_version'] == 1 and body['eaten']['kcal'] == 250
    assert log(client, version=1, portion=1).status_code == 200
    future = client.get('/api/today?date=2026-12-10').json()
    assert future['plan_version'] == 2 and future['eaten']['kcal'] == 0 and future['editable'] is False
    assert client.get('/api/today?date=2026-12-17').json()['plan_status'] == 'none'


def test_agent_calendar_and_global_warning(daily, profile, meals, catalog, monkeypatch):
    from app.core import assess
    from app.schemas import Profile, Meal
    client, _ = daily
    monkeypatch.setattr('app.main.run_agent', lambda p, c, model, mode: {
        'profile': p.model_dump(), 'meals': meals,
        'assessment': assess(p, [Meal(**m) for m in meals], c)})
    proposal = client.post('/api/proposals', json={'profile': profile, 'week_start': '2026-11-30'}).json()
    assert proposal['week_start'] == '2026-11-30' and proposal['kind'] == 'week_plan'
    client.post(f'/api/proposals/{proposal["id"]}/approve', json={'confirm': True})
    catalog['ingredients']['rice']['price_per_unit'] = 100
    result = client.get('/api/today').json()
    assert any(v['code'] == 'budget' for v in result['plan_violations'])
    assert not any(v['code'] == 'budget' for v in result['violations'])


def test_delete_then_relog_uses_replacement_meal(daily, profile, meals):
    client, _ = daily
    approve(client, profile, meals)
    old = log(client, portion=0.25).json()
    assert old['eaten']['kcal'] == 125
    changed = [dict(m, servings=1.25 if m['day'] == 4 and m['meal'] == 'breakfast' else 1) for m in meals]
    # Correct the old log first; a logged meal is now protected on every approval path.
    assert client.delete('/api/meal-logs?date=2026-12-03&meal=breakfast&plan_version=1').status_code == 200
    approve(client, dict(profile, kcal_max=1800), changed)
    new = log(client, version=2, portion=1).json()
    assert new['id'] != old['id'] and new['plan_version'] == 2
    assert new['eaten']['kcal'] == 625

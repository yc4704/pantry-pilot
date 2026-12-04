from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas import Profile, Meal
from app.core import assess
from app.portions import repair_portions


@pytest.fixture
def setup(tmp_path, catalog, profile, meals, monkeypatch):
    from app import calendar
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 3, 15, tzinfo=timezone.utc))
    monkeypatch.setenv('APP_TIMEZONE', 'America/New_York')
    profile.update(budget=100, training_days=list(range(1, 8)),
                   training_targets={'kcal_min': 1400, 'kcal_max': 1600, 'protein_min': 50},
                   rest_targets={'kcal_min': 1000, 'kcal_max': 1200, 'protein_min': 40})
    path = tmp_path / 'checkins.db'
    client = TestClient(create_app(catalog=catalog, db_path=path))
    response = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-11-30'})
    assert response.status_code == 200, response.text
    saved = client.post('/api/proposals/' + response.json()['id'] + '/approve', json={'confirm': True})
    assert saved.status_code == 200, saved.text
    return client, path, profile, meals


def checkin(client, result='rest', version=1, **extra):
    return client.post('/api/checkins', json={'date': '2026-12-03', 'result': result, 'plan_version': version, **extra})


def eat(client, slot='breakfast', portion=0.5, version=1):
    return client.put('/api/meal-logs', json={'date': '2026-12-03', 'meal': slot, 'portion': portion, 'plan_version': version})


def accept(client, proposal):
    return client.post('/api/proposals/' + proposal['id'] + '/approve', json={'confirm': True})


def test_target_validation_fallback_and_daily_repair(catalog, profile, meals):
    for bad in ({'training_days': [4, 4]}, {'training_days': [0]}, {'training_days': [True]},
                {'rest_targets': {'kcal_min': 2000, 'kcal_max': 1000, 'protein_min': 40}}):
        with pytest.raises(ValueError):
            Profile(**(profile | bad))
    p = Profile(**(profile | {'budget': 100, 'training_days': [4],
        'training_targets': {'kcal_min': 1800, 'kcal_max': 2000, 'protein_min': 70}}))
    before = assess(p, [Meal(**m) for m in meals], catalog)
    assert before['days'][3]['day_type'] == 'training'
    assert before['days'][0]['kcal_min'] == 1400
    assert not before['passed']
    repaired, _ = repair_portions(p, [Meal(**m) for m in meals], catalog)
    assert assess(p, repaired, catalog)['passed']
    assert sum(m.servings for m in repaired if m.day == 4) > 3
    assert sum(m.servings for m in repaired if m.day == 1) == 3


def test_checkin_uses_eaten_locks_logged_meal_and_requires_approval(setup):
    client, _, profile, original = setup
    logged = eat(client).json()
    result = checkin(client).json()
    proposal = result['proposal']
    assert proposal['kind'] == 'day_adjust' and proposal['assessment']['passed']
    assert proposal['projected']['kcal'] <= 1200
    assert proposal['eaten']['kcal'] == 250
    assert [m for m in proposal['meals'] if m['day'] != 4 or m['meal'] == 'breakfast'] == [m for m in original if m['day'] != 4 or m['meal'] == 'breakfast']
    assert client.get('/api/plans/latest').json()['version'] == 1
    today = client.get('/api/today').json()
    assert today['day_type'] == 'rest' and today['targets']['kcal_max'] == 1200
    assert today['checkin']['result'] == 'rest'
    saved = accept(client, proposal)
    assert saved.status_code == 200, saved.text
    assert saved.json()['profile']['pantry'] == profile['pantry']
    assert client.get('/api/meal-logs').json()[0] == logged
    today = client.get('/api/today').json()
    assert today['projected']['kcal'] == proposal['projected']['kcal']
    assert today['violations'] == []


@pytest.mark.parametrize('mutation', ['log', 'undo', 'checkin', 'plan'])
def test_stale_adjustment_rejected(setup, mutation):
    client, _, profile, meals = setup
    eat(client)
    proposal = checkin(client).json()['proposal']
    if mutation == 'log':
        eat(client, 'lunch')
    elif mutation == 'undo':
        client.delete('/api/meal-logs?date=2026-12-03&meal=breakfast&plan_version=1')
    elif mutation == 'checkin':
        checkin(client, 'as_planned')
    else:
        p = client.post('/api/proposals/manual', json={'profile': profile, 'meals': meals, 'week_start': '2026-12-07'}).json()
        assert accept(client, p).status_code == 200
    assert accept(client, proposal).status_code == 409


def test_all_logged_no_proposal_and_restart(setup, catalog):
    client, path, _, _ = setup
    for slot in ('breakfast', 'lunch', 'dinner'):
        eat(client, slot, 1)
    result = checkin(client).json()
    assert result['proposal'] is None
    other = TestClient(create_app(catalog=catalog, db_path=path))
    assert other.get('/api/checkins?date=2026-12-03').json()['result'] == 'rest'
    today = other.get('/api/today').json()
    assert today['projected']['kcal'] == 1500
    assert any(v['code'] == 'calories' for v in today['violations'])


def test_no_solution_no_silent_relaxation(setup, catalog):
    client, _, _, _ = setup
    # Current budget becomes impossible; the check-in must not bypass it.
    catalog['ingredients']['rice']['price_per_unit'] = 100
    result = checkin(client).json()
    proposal = result['proposal']
    assert proposal['status'] == 'needs_changes' and not proposal['assessment']['passed']
    assert accept(client, proposal).status_code == 422
    assert client.get('/api/plans/latest').json()['version'] == 1


def test_as_planned_reverts_approved_override(setup):
    client, _, _, _ = setup
    proposal = checkin(client).json()['proposal']
    assert accept(client, proposal).status_code == 200
    result = checkin(client, 'as_planned', version=2).json()
    assert result['new_day_type'] == 'training'
    assert result['proposal'] is not None and result['proposal']['assessment']['passed']
    assert accept(client, result['proposal']).status_code == 200
    assert client.get('/api/today').json()['targets']['kcal_min'] == 1400


def test_same_type_records_only_and_bad_inputs(setup):
    client, _, _, _ = setup
    assert checkin(client, 'as_planned', intensity='hard', soreness=3, energy=1).json()['proposal'] is None
    assert checkin(client, intensity='hard').status_code == 422
    assert checkin(client, soreness=4).status_code == 422
    assert checkin(client, version=9).status_code == 409
    assert checkin(client, date='2026-12-02').status_code == 409
    assert client.get('/api/checkins?date=2026-12-02').json() is None


def test_adjustment_approval_expires_at_midnight(setup, monkeypatch):
    from app import calendar
    client, _, _, _ = setup
    proposal = checkin(client).json()['proposal']
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
    assert accept(client, proposal).status_code == 409


def test_next_day_adjustment_keeps_previous_actual_consumption(setup, monkeypatch):
    from app import calendar
    client, _, _, _ = setup
    eat(client)
    first = checkin(client).json()['proposal']
    assert accept(client, first).status_code == 200
    monkeypatch.setattr(calendar, 'utc_now', lambda: datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
    second = checkin(client, version=2, date='2026-12-04').json()['proposal']
    assert second['assessment']['passed'], second['assessment']['violations']
    assert second['assessment']['days'][3]['kcal'] == first['projected']['kcal']
    assert accept(client, second).status_code == 200


def test_latest_refreshes_consumption_after_approval(setup):
    client, _, _, _ = setup
    eat(client)
    proposal = checkin(client).json()['proposal']
    assert accept(client, proposal).status_code == 200
    eat(client, portion=1, version=2)
    latest = client.get('/api/plans/latest').json()
    assert not latest['assessment']['passed']
    assert latest['assessment']['days'][3]['kcal'] == client.get('/api/today').json()['projected']['kcal']
    assert latest['projected'] == latest['assessment']['projected']
    assert latest['eaten']['kcal'] == 500
    assert latest['approval_snapshot']['eaten']['kcal'] == 250


def test_week_search_uses_both_daily_target_sets(catalog, profile):
    import copy
    from app.practical import repair_week
    c = copy.deepcopy(catalog)
    c['recipes'] = [dict(c['recipes'][0], id=slot, title=slot, meal_types=[slot]) for slot in ('breakfast', 'lunch', 'dinner')]
    c['meal_quality_policy'] = {'version': 'test', 'breakfast_repeat_limit': 7, 'main_repeat_limit': 7,
        'consecutive_slot_limit': 7, 'recipes': {slot: {'min': 0.5, 'max': 2, 'preferred': 1}
                                              for slot in ('breakfast', 'lunch', 'dinner')}}
    p = Profile(**(profile | {'budget': 100, 'training_days': [4],
        'training_targets': {'kcal_min': 1900, 'kcal_max': 2100, 'protein_min': 75}}))
    repaired, event = repair_week(p, [], c, c['recipes'])
    checked = assess(p, repaired, c)
    assert checked['passed'], event
    assert 1900 <= checked['days'][3]['kcal'] <= 2100
    assert 1400 <= checked['days'][0]['kcal'] <= 1600
    from evaluation.independent import score, practical_score
    serialized = [m.model_dump() for m in repaired]
    assert score(p.model_dump(), serialized, c)['all_constraints_met']
    assert practical_score(p.model_dump(), serialized, c)['practical_checks_met']


def test_agent_receives_explicit_daily_targets(catalog, profile, meals):
    import json
    from app.agent import run_agent
    class Model:
        name = 'test-only'
        def complete(self, messages, schema):
            self.messages = messages
            return json.dumps({'meals': meals})
    p = Profile(**(profile | {'training_days': [4],
        'training_targets': {'kcal_min': 1800, 'kcal_max': 2000, 'protein_min': 70}}))
    model = Model()
    run_agent(p, catalog, model, mode='verify_only')
    targets = json.loads(model.messages[1]['content'])['daily_targets']
    assert targets[3]['kcal_min'] == 1800 and targets[3]['day_type'] == 'training'
    assert targets[0]['kcal_min'] == 1400
